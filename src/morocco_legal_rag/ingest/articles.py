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
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from morocco_legal_rag.article_ref import canonical_article_number
from morocco_legal_rag.ingest.normalize import clean_text, search_text
from morocco_legal_rag.ingest.pdf import PageText
from morocco_legal_rag.schemas import Language, ParsedArticle

# Hierarchy levels, outermost first. Arabic: الكتاب (Livre), القسم (Titre), الباب (Chapitre),
# الفرع (Section), القسم الفرعي (Sous-section).
FR_LEVELS = ("Livre", "Titre", "Chapitre", "Section", "Sous-section")
AR_LEVELS = ("الكتاب", "القسم", "الباب", "الفرع", "القسم الفرعي")

_FR_ORDINAL = r"(?:premier|PREMIER|Premier|préliminaire|unique|[IVXLC]+|\d+)"
_FR_HEADING = re.compile(
    rf"^(?P<level>Sous-section|Livre|Titre|Chapitre|Section)\s+{_FR_ORDINAL}(?:\s*:.*)?$"
)
_AR_HEADING = re.compile(
    r"^(?P<level>القسم الفرعي|الكتاب|القسم|الباب|الفرع)\s+ال\S+"
    r"(?:\s+(?:عشر|والعشرون|والثلاثون))?\s*(?::.*)?$"
)
_FR_ARTICLE = re.compile(r"^Article\s+(?P<num>premier|\d+(?:\s+(?:bis|ter|quater))?)\s*$")
_AR_ARTICLE = re.compile(r"^المادة\s+(?P<num>\d+(?:\s+(?:مكررة|مكرر))?|الأولى)\s*$")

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


def parse_articles(
    pages: Iterable[PageText], law_id: str, language: Language
) -> list[ParsedArticle]:
    """Split a document's pages into articles.

    Args:
        pages: Extracted pages, in order.
        law_id: The manifest ``law_id`` of the document.
        language: Language of the document.

    Returns:
        The articles in document order.
    """
    pages = list(pages)
    if language is Language.AR:
        heading_re, article_re, levels = _AR_HEADING, _AR_ARTICLE, AR_LEVELS
    else:
        heading_re, article_re, levels = _FR_HEADING, _FR_ARTICLE, FR_LEVELS
    notes = _NoteIndex(pages)

    articles: list[ParsedArticle] = []
    path: list[str | None] = [None] * len(levels)
    current: _Open | None = None
    heading_level: int | None = None  # set while a structural heading title may continue
    started = False

    def close() -> None:
        nonlocal current
        if current is not None:
            articles.append(_finish(current, law_id, language, notes))
            current = None

    for page in pages:
        for line, line_markers in zip(page.lines, page.markers, strict=True):
            if match := heading_re.match(line):
                close()
                started = True
                level = levels.index(match["level"])
                path[level] = line
                path[level + 1 :] = [None] * (len(levels) - level - 1)
                heading_level = level
                continue
            if match := article_re.match(line):
                if not started:
                    continue  # articles of the promulgation dahir, before the code itself
                close()
                heading_level = None
                number = canonical_article_number(match["num"])
                current = _Open(
                    number=number,
                    hierarchy=[p for p in path if p is not None],
                    page_start=page.page,
                    page_end=page.page,
                    ocr=page.ocr,
                )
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


def _finish(article: _Open, law_id: str, language: Language, notes: _NoteIndex) -> ParsedArticle:
    # Clean each paragraph on its own: one line of text per paragraph, with its start page.
    cleaned = [(clean_text(p, language), page) for p, page in _paragraphs(article.lines)]
    paragraphs = [(p, page) for p, page in cleaned if p]
    text = "\n".join(p for p, _ in paragraphs)
    resolved = [notes.resolve(page, marker) for page, marker in article.markers]
    return ParsedArticle(
        law_id=law_id,
        language=language,
        article_number=article.number,
        hierarchy_path=[clean_text(h, language) for h in article.hierarchy],
        text=text,
        search_text=search_text(text, language),
        notes=list(dict.fromkeys(clean_text(n, language) for n in resolved if n)),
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
