"""Split extracted page text into articles, with the Livre > Titre > Chapitre path of each.

The input is the page list from :func:`morocco_legal_rag.ingest.pdf.extract_pages`. A line is
an article heading ("Article 12", "Article premier", "المادة 12") or a structural heading
("Livre II : ...", "الباب الأول: ...") only when it matches the whole line, so references
inside the text ("l'article 37 ci-dessus", "المادة 172 أعلاه") are never taken for headings.

Text before the first structural heading (the promulgation dahir and preamble) is not an
article and is skipped. A structural heading may wrap onto several lines: lines between it
and the next heading or article are part of its title.

Footnote markers carried by an article's lines are resolved to the footnotes printed on the
same page (footnote numbering is not unique across the official Arabic PDF).

Law-specific settings (heading words, uppercase headings, hierarchy levels, heading rules,
related texts) come from a :class:`~morocco_legal_rag.ingest.profile.ParseProfile`; the
default profile is the Code du travail behavior.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from morocco_legal_rag.article_ref import canonical_article_number
from morocco_legal_rag.ingest.normalize import clean_text, search_text
from morocco_legal_rag.ingest.pdf import PageText
from morocco_legal_rag.ingest.profile import (
    DEFAULT_PROFILE,
    ParseProfile,
)
from morocco_legal_rag.schemas import Language, ParsedArticle

_FR_ORDINALS = ("premier", "PREMIER", "Premier", "préliminaire", "unique")
_AR_TENS = r"(?:\s+(?:عشر|والعشرون|والثلاثون))?"


@dataclass(frozen=True)
class _Patterns:
    heading: re.Pattern[str]
    article: re.Pattern[str]
    levels: dict[str, int]  # level name (casefolded for French) -> index, outermost first
    casefold: bool
    extra: tuple[tuple[re.Pattern[str], int], ...] = ()  # (heading, level index)


def _alternation(words: Iterable[str]) -> str:
    """Longest first, so that "القسم الفرعي" is tried before "القسم"."""
    return "|".join(re.escape(w) for w in sorted(words, key=lambda w: (-len(w), w)))


def _patterns(profile: ParseProfile, language: Language) -> _Patterns:
    colon = r"\s*:?" if profile.heading_rules.allow_colon else ""
    space = r"\s*" if profile.article_number_space_optional else r"\s+"
    if language is Language.AR:
        heading = re.compile(
            rf"^(?P<level>{_alternation(profile.levels_ar)})\s+ال\S+{_AR_TENS}\s*(?::.*)?$"
        )
        article = re.compile(
            rf"^(?:{_alternation(profile.article_words_ar)})"
            rf"{space}(?P<num>\d+(?:\s+(?:مكررة|مكرر))?|الأولى){colon}\s*$"
        )
        levels_ar = {w: i for i, w in enumerate(profile.levels_ar)}
        extra = tuple(
            (re.compile(rf"^{re.escape(h.text)}\s*(?::.*)?$"), levels_ar[h.level])
            for h in profile.extra_headings_ar
        )
        return _Patterns(heading, article, levels_ar, False, extra)
    ordinals = "|".join(re.escape(o) for o in (*_FR_ORDINALS, *profile.fr_extra_ordinals))
    flags = re.IGNORECASE if profile.fr_headings_ignore_case else 0
    heading = re.compile(
        rf"^(?P<level>{_alternation(profile.levels_fr)})\s+(?:{ordinals}|[IVXLC]+|\d+)(?:\s*:.*)?$",
        flags,
    )
    article = re.compile(
        rf"^(?:{_alternation(profile.article_words_fr)})"
        rf"\s+(?P<num>premier|\d+(?:\s+(?:bis|ter|quater))?){colon}\s*$"
    )
    fold = profile.fr_headings_ignore_case
    levels = {(w.casefold() if fold else w): i for i, w in enumerate(profile.levels_fr)}
    return _Patterns(heading, article, levels, fold)


_PARAGRAPH_END = re.compile(r"[.:;؛]$")
_COMPOUND_BREAK = re.compile(r"\w-$")
LIST_ITEM = re.compile(
    r"^(?:[-\u2013\u2022]\s|\d+\s*[-\u2013.)]\s|[a-z]\)\s|[IVX]+\.\s|(?:أولا|ثانيا|ثالثا|رابعا):)"
)


@dataclass
class _Open:
    number: str
    hierarchy: list[str]
    page_start: int
    page_end: int
    ocr: bool
    lines: list[tuple[str, int]] = field(default_factory=list)  # (line, page)
    markers: list[tuple[int, str]] = field(default_factory=list)  # (page, footnote number)
    related: list[str] = field(default_factory=list)  # article IDs of related texts


def number_key(number: str) -> tuple[int, ...]:
    """Sort key of a canonical article number: "16-bis" comes after "16", before "17"."""
    suffixes = {"bis": 1, "ter": 2, "quater": 3}
    key: list[int] = []
    for part in number.split("-"):
        key.append(int(part) * 10 if part.isdigit() else suffixes.get(part, 9))
    return tuple(key)


def heading_signals(
    page: PageText, index: int, number: str, previous: str | None, profile: ParseProfile
) -> list[str]:
    """The signals saying that line ``index`` of ``page`` is not an article heading."""
    rules = profile.heading_rules
    signals: list[str] = []
    size = page.line_sizes[index] if index < len(page.line_sizes) else 0.0
    if size and page.body_size and size < rules.min_size_ratio * page.body_size:
        signals.append("small")
    if index < len(page.line_extents) and page.width:
        x0, x1 = page.line_extents[index]
        if abs((x0 + x1) / 2 - page.width / 2) > rules.center_tolerance * page.width:
            signals.append("margin")
    if previous is not None and number_key(number) <= number_key(previous):
        signals.append("not_rising")
    return signals


def parse_articles(
    pages: Iterable[PageText],
    law_id: str,
    language: Language,
    profile: ParseProfile = DEFAULT_PROFILE,
    rejected: list[dict[str, object]] | None = None,
) -> list[ParsedArticle]:
    """Split a document's pages into articles.

    Args:
        pages: Extracted pages, in order.
        law_id: The manifest ``law_id`` of the document.
        language: Language of the document.
        profile: The law's parsing settings (default: the Code du travail behavior).
        rejected: If given, every heading candidate rejected by the heading rules is
            appended to it (page, line, number, signals), for the parse report.

    Returns:
        The articles in document order.
    """
    pages = list(pages)
    patterns = _patterns(profile, language)
    rules = profile.heading_rules
    excerpt_of = next((r.law_id for r in profile.related if r.from_rejected_headings), None)
    notes = _NoteIndex(pages)

    articles: list[ParsedArticle] = []
    path: list[str | None] = [None] * len(patterns.levels)
    current: _Open | None = None
    heading_level: int | None = None  # set while a structural heading title may continue
    started = False

    def close() -> None:
        nonlocal current
        if current is not None:
            articles.append(_finish(current, law_id, language, notes, profile))
            current = None

    for page in pages:
        for index, (line, line_markers) in enumerate(zip(page.lines, page.markers, strict=True)):
            level: int | None = None
            if match := patterns.heading.match(line):
                name = match["level"].casefold() if patterns.casefold else match["level"]
                level = patterns.levels[name]
            else:
                level = next((i for p, i in patterns.extra if p.match(line)), None)
            if level is not None:
                close()
                started = True
                path[level] = line
                path[level + 1 :] = [None] * (len(patterns.levels) - level - 1)
                heading_level = level
                continue
            if match := patterns.article.match(line):
                if not started:
                    continue  # articles of the promulgation dahir, before the code itself
                number = canonical_article_number(match["num"])
                previous = current.number if current is not None else None
                signals = (
                    heading_signals(page, index, number, previous, profile) if rules.enabled else []
                )
                if len(signals) >= rules.reject_when:
                    if rejected is not None:
                        rejected.append(
                            {
                                "language": language.value,
                                "page": page.page,
                                "line": line,
                                "number": number,
                                "after_article": previous,
                                "signals": signals,
                                "size": page.line_sizes[index],
                                "extent": list(page.line_extents[index]),
                                "dropped": rules.drop_rejected,
                            }
                        )
                    if current is not None and excerpt_of is not None:
                        current.related.append(f"{excerpt_of}:{number}")
                    if rules.drop_rejected:
                        continue
                    match = None
                if match is not None:
                    close()
                    heading_level = None
                    current = _Open(
                        number=number,
                        hierarchy=[p for p in path if p is not None],
                        page_start=page.page,
                        page_end=page.page,
                        ocr=page.ocr,
                    )
            if match is not None:
                pass
            elif heading_level is not None:
                title = path[heading_level]
                path[heading_level] = f"{title} {line}" if title else line
                continue
            elif current is not None:
                current.lines.append((line, page.page))
                current.page_end = page.page
                current.ocr = current.ocr or page.ocr
            if current is not None:
                current.markers.extend((page.page, m) for m in line_markers)
    close()
    return articles


class _NoteIndex:
    """Footnotes by page, to resolve the markers found in article lines."""

    def __init__(self, pages: list[PageText]) -> None:
        self._by_page = {p.page: p.footnotes for p in pages}
        self._markers_by_page = {p.page: [m for ms in p.markers for m in ms] for p in pages}

    def resolve(self, page: int, marker: str) -> str | None:
        notes = self._by_page.get(page, [])
        for note in notes:
            if note.number == marker:
                return note.text
        # Fallback: the source sometimes prints a note without its number. Use it when it is
        # the only unnumbered note and this is the only marker without a numbered note.
        unnumbered = [n for n in notes if n.number is None]
        numbered = {n.number for n in notes}
        orphans = [m for m in self._markers_by_page.get(page, []) if m not in numbered]
        if len(unnumbered) == 1 and orphans == [marker]:
            return unnumbered[0].text
        return None


def related_notes(
    notes: list[str], profile: ParseProfile, language: Language
) -> tuple[list[str], list[str]]:
    """Article IDs of related texts referenced in ``notes``, and the notes.

    A note is cut after the sentence holding its last reference when the profile says so
    (the quoted excerpt of the related text that follows is dropped).
    """
    related: list[str] = []
    kept: list[str] = []
    for note in notes:
        for other in profile.related:
            pattern = other.note_patterns.get(language.value)
            if not pattern:
                continue
            matches = list(re.finditer(pattern, note))
            if other.link:
                related += [
                    f"{other.law_id}:{canonical_article_number(number)}"
                    for m in matches
                    for number in _reference_numbers(m)
                ]
            if matches and other.trim_notes:
                note = note[: _sentence_end(note, matches[-1].end())].rstrip()
        kept.append(note)
    return related, kept


_LISTED_NUMBER = re.compile(r"\d+|premier|الأولى")


def _reference_numbers(match: re.Match[str]) -> list[str]:
    """The article numbers of one reference: a ``num`` group, or a ``nums`` list group."""
    groups = match.groupdict()
    if groups.get("nums"):
        return _LISTED_NUMBER.findall(groups["nums"])
    return [groups["num"]] if groups.get("num") else []


_SENTENCE_END = re.compile(r"[.؛](?=\s|$)")


def _sentence_end(text: str, start: int) -> int:
    """End of the sentence running at ``start`` (just after its full stop)."""
    match = _SENTENCE_END.search(text, start)
    return match.end() if match else len(text)


def _finish(
    article: _Open,
    law_id: str,
    language: Language,
    notes: _NoteIndex,
    profile: ParseProfile = DEFAULT_PROFILE,
) -> ParsedArticle:
    # Clean each paragraph on its own: one line of text per paragraph, with its start page.
    cleaned = [(clean_text(p, language), page) for p, page in _paragraphs(article.lines)]
    paragraphs = [(p, page) for p, page in cleaned if p]
    text = "\n".join(p for p, _ in paragraphs)
    resolved = [notes.resolve(page, marker) for page, marker in article.markers]
    note_texts = list(dict.fromkeys(clean_text(n, language) for n in resolved if n))
    related, note_texts = related_notes(note_texts, profile, language)
    return ParsedArticle(
        law_id=law_id,
        language=language,
        article_number=article.number,
        hierarchy_path=[clean_text(h, language) for h in article.hierarchy],
        text=text,
        search_text=search_text(text, language),
        notes=note_texts,
        related_ids=list(dict.fromkeys([*article.related, *related])),
        paragraph_pages=[page for _, page in paragraphs],
        page_start=article.page_start,
        page_end=article.page_end,
        ocr=article.ocr,
    )


def _paragraphs(lines: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Re-flow layout lines, top to bottom, into paragraphs (alinéas and list items).

    A new paragraph starts after a line ending in ``.``, ``:`` or ``;``, and at every list
    item. Other lines continue the current paragraph. Each paragraph keeps the page it
    starts on.
    """
    paragraphs: list[tuple[str, int]] = []
    for line, page in lines:
        if not paragraphs or _PARAGRAPH_END.search(paragraphs[-1][0]) or LIST_ITEM.match(line):
            paragraphs.append((line, page))
            continue
        text, start = paragraphs[-1]
        # A compound word split across lines keeps its hyphen and gets no space.
        joiner = "" if _COMPOUND_BREAK.search(text) else " "
        paragraphs[-1] = (text + joiner + line, start)
    return paragraphs
