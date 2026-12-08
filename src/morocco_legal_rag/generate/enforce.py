"""Citation enforcement: reject any answer that is not fully backed by the excerpts.

Rules, checked on the model's JSON output:

1. The output is the expected JSON object.
2. Every paragraph has at least one citation.
3. Every cited chunk_id is one of the excerpts.
4. Every quote has at least 3 words and is found in the cited excerpt's text after
   normalisation (search folding + whitespace); the printed span is kept for display. A
   quote that stops at the colon announcing a list is shown with the list (the printed
   span is extended through its items, see :func:`~.quotes.through_list`).
5. A cited stale French excerpt comes with a citation of the Arabic excerpt of the same
   article.
6. The paragraphs are written in the answer language (Arabic or Latin script).
7. Every number a paragraph states (digits or French or Arabic words) is stated by its
   quotes, an article number or a law title or number: a figure the model adds or changes
   without quoting it is rejected (see :mod:`~.numbers`).
8. Outside its quotes, a paragraph uses only the answer's script: Latin letters in a French
   answer; Arabic letters in an Arabic one, plus Latin for French names (law titles,
   "CNSS"). Digits, punctuation and symbols are free; a letter or mark of any other script
   (Thai, Cyrillic, CJK...) is rejected, whatever the model or its thinking budget.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from morocco_legal_rag.generate.llm import MIN_QUOTE_WORDS, Excerpt
from morocco_legal_rag.generate.numbers import dual_two, law_numbers, numbers_in
from morocco_legal_rag.generate.quotes import find_quote_span, through_list
from morocco_legal_rag.lang.script import detect_script
from morocco_legal_rag.schemas import Language


@dataclass(frozen=True)
class CheckedCitation:
    """A citation that passed every rule."""

    excerpt: Excerpt
    quote: str  # as written by the model
    printed: str  # the matching span of the excerpt, as printed


@dataclass(frozen=True)
class CheckedParagraph:
    """A paragraph and its checked citations."""

    text: str
    citations: list[CheckedCitation]


@dataclass
class Checked:
    """The outcome of checking one model output."""

    refuse: bool = False
    paragraphs: list[CheckedParagraph] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """No rule was broken."""
        return not self.violations


def check_output(raw: str, excerpts: list[Excerpt], answer_language: Language) -> Checked:
    """Parse and check a model output against the excerpts it was given."""
    try:
        data: Any = json.loads(raw)
    except json.JSONDecodeError:
        return Checked(violations=["the output is not a JSON object"])
    if not isinstance(data, dict) or not isinstance(data.get("paragraphs"), list):
        return Checked(violations=['the output must be {"refuse": ..., "paragraphs": [...]}'])
    if data.get("refuse") is True:
        return Checked(refuse=True)
    if not data["paragraphs"]:
        return Checked(violations=["the answer has no paragraphs"])

    by_id = {e.chunk_id: e for e in excerpts}
    result = Checked()
    for index, item in enumerate(data["paragraphs"], start=1):
        text = str(item.get("text", "")).strip() if isinstance(item, dict) else ""
        citations = item.get("citations", []) if isinstance(item, dict) else []
        if not text:
            result.violations.append(f"paragraph {index} is empty")
            continue
        if not citations:
            result.violations.append(f"paragraph {index} has no citation")
        checked: list[CheckedCitation] = []
        for citation in citations if isinstance(citations, list) else []:
            problem, ok = _check_citation(citation, by_id, index)
            if problem:
                result.violations.append(problem)
            elif ok is not None:
                checked.append(ok)
        _check_language(text, checked, answer_language, index, result.violations)
        _check_script(text, checked, answer_language, index, result.violations)
        _check_numbers(text, checked, excerpts, index, result.violations)
        result.paragraphs.append(CheckedParagraph(text, checked))
    _check_stale_french(result, excerpts)
    return result


def _check_citation(
    citation: object, by_id: dict[str, Excerpt], index: int
) -> tuple[str | None, CheckedCitation | None]:
    if not isinstance(citation, dict):
        return f"paragraph {index}: a citation must be an object", None
    chunk_id = str(citation.get("chunk_id", ""))
    quote = str(citation.get("quote", ""))
    excerpt = by_id.get(chunk_id)
    if excerpt is None:
        return f"paragraph {index} cites {chunk_id!r}, which is not one of the excerpts", None
    if len(quote.split()) < MIN_QUOTE_WORDS:
        return (
            f"paragraph {index}: the quote from {chunk_id} is under {MIN_QUOTE_WORDS} words",
            None,
        )
    span = find_quote_span(quote, excerpt.text, excerpt.language)
    if span is None:
        return (
            f"paragraph {index}: the quote {quote[:60]!r} is not in the text of {chunk_id}",
            None,
        )
    start, end = span
    end, _ = through_list(excerpt.text, end, start)
    return None, CheckedCitation(excerpt, quote, excerpt.text[start:end])


def _check_numbers(
    text: str,
    citations: list[CheckedCitation],
    excerpts: list[Excerpt],
    index: int,
    violations: list[str],
) -> None:
    if not citations:
        return  # already rejected for its missing or invalid citations
    stated = numbers_in(text) - law_numbers(text)
    if not stated:
        return
    allowed: set[float] = set()
    for citation in citations:
        allowed |= numbers_in(citation.printed) | numbers_in(citation.quote)
        allowed |= dual_two(citation.printed)
    for excerpt in excerpts:
        names = f"{excerpt.article_number} {excerpt.law_title} {excerpt.law_of_fr or ''}"
        allowed |= numbers_in(names)
    missing = sorted(stated - allowed)
    if missing:
        shown = ", ".join(f"{n:g}" for n in missing)
        violations.append(
            f"paragraph {index} states {shown}, which its quotes do not: quote the passage "
            "that states it, or leave it out"
        )


def _check_language(
    text: str,
    citations: list[CheckedCitation],
    language: Language,
    index: int,
    violations: list[str],
) -> None:
    prose = text
    for citation in citations:
        prose = prose.replace(citation.quote, " ")
    script = detect_script(prose)
    if language is Language.FR and script == "ar":
        violations.append(f"paragraph {index} is not written in French")
    elif language is Language.AR and script == "fr":
        violations.append(f"paragraph {index} is not written in Arabic")


LATIN_RANGES = ((0x0041, 0x024F), (0x0300, 0x036F), (0x1E00, 0x1EFF))
"""Basic Latin to Latin Extended-B, combining accents, Latin Extended Additional."""
ARABIC_RANGES = (
    (0x0600, 0x06FF),
    (0x0750, 0x077F),
    (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
)
"""Arabic, Arabic Supplement, Extended-A, Presentation Forms A and B."""


def _in(ranges: tuple[tuple[int, int], ...], char: str) -> bool:
    code = ord(char)
    return any(low <= code <= high for low, high in ranges)


def foreign_letters(text: str, language: Language) -> list[str]:
    """Letters, marks and digits of ``text`` outside the scripts ``language`` allows.

    French: Latin. Arabic: Arabic and Latin. ASCII and Arabic-Indic digits are allowed in
    both; punctuation, symbols and spaces are never counted.
    """
    allowed = LATIN_RANGES if language is Language.FR else LATIN_RANGES + ARABIC_RANGES
    found: dict[str, None] = {}
    for char in text:
        category = unicodedata.category(char)
        if category[0] not in "LMN" or ("0" <= char <= "9"):
            continue
        if category == "Nd" and _in(ARABIC_RANGES, char):
            continue  # Arabic-Indic digits
        if category[0] == "N" and category != "Nd":
            continue  # fractions, superscripts: symbols in effect
        if not _in(allowed, char):
            found[char] = None
    return list(found)


def _check_script(
    text: str,
    citations: list[CheckedCitation],
    language: Language,
    index: int,
    violations: list[str],
) -> None:
    prose = text
    for citation in citations:
        prose = prose.replace(citation.quote, " ")
    foreign = foreign_letters(prose, language)
    if foreign:
        shown = " ".join(f"U+{ord(c):04X}" for c in foreign[:5])
        written = "French (Latin script)" if language is Language.FR else "Arabic script"
        violations.append(
            f"paragraph {index} has letters of another script ({shown}): write it in {written} only"
        )


def _check_stale_french(result: Checked, excerpts: list[Excerpt]) -> None:
    cited = [c.excerpt for p in result.paragraphs for c in p.citations]
    arabic_articles = {e.article_number for e in cited if e.language is Language.AR}
    for excerpt in dict.fromkeys(cited):
        if excerpt.stale_french and excerpt.article_number not in arabic_articles:
            has_arabic = any(
                e.language is Language.AR and e.article_number == excerpt.article_number
                for e in excerpts
            )
            hint = " (it is in the excerpts)" if has_arabic else ""
            result.violations.append(
                f"{excerpt.chunk_id} may be outdated: also cite the Arabic text of article "
                f"{excerpt.article_number}{hint}"
            )
