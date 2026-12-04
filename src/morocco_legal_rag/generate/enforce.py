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
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from morocco_legal_rag.generate.llm import MIN_QUOTE_WORDS, Excerpt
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
