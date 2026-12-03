"""PDF page text extraction, rebuilt from glyph positions, with an OCR fallback.

Why glyph positions: the official Arabic PDFs (Microsoft Word exports) store text runs out of
reading order, so both PyMuPDF's plain and sorted text modes scramble letters and words.
Rebuilding each line from individual glyphs fixes this:

1. Fake-bold overprints (the same glyph drawn twice, offset by under a point) are dropped.
2. Glyphs are grouped into lines by baseline; lines are ordered top to bottom, and the
   glyphs of a line by x.
3. Word spaces come from the horizontal gaps between glyphs. In Arabic the file's own space
   characters are misplaced and are ignored; in French they are kept.
4. Lam-alef ligatures are stored as a zero-width alef next to a lam that carries the whole
   glyph box. The pair is re-ordered to lam + alef.
5. Arabic lines are converted from visual to logical (Unicode storage) order: the line is
   reversed, but runs of digits and Latin text keep their left-to-right order, so
   "19.12" stays "19.12". All text returned here is in logical order.
6. Superscript footnote markers are removed from the line text and recorded per line.
   Footnote text (smaller type below the body) is returned separately; page numbers are
   removed.

A page with no text layer is OCR'd with Tesseract when it is available (see
:mod:`morocco_legal_rag.ingest.ocr`); every OCR'd page is logged and flagged.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import pymupdf

from morocco_legal_rag.ingest import ocr
from morocco_legal_rag.schemas import Language

log = logging.getLogger(__name__)

MIN_TEXT_LAYER_CHARS = 20
"""A page whose text layer has fewer non-space characters than this is treated as scanned."""

_SAME_LINE_TOLERANCE = 2.0  # points between baselines of glyphs on the same line
_WORD_GAP_EM = 0.12  # a gap wider than this fraction of the font size is a word space
_SMALL_TYPE_RATIO = 0.9  # type smaller than this fraction of the body size is a note or marker
_DUPLICATE_OFFSET = 1.0  # points: a repeated glyph this close is a fake-bold overprint
_ZERO_WIDTH = 0.01

# Page numbers are printed "- 12 -"; a bare number is a footnote marker, not a page number.
_PAGE_NUMBER = re.compile(r"^[-\u2013]\s*\d+\s*[-\u2013]$")
_NOTE_NUMBER = re.compile(r"^(\d+)\s*(?:-\s*|$)")
_UNNUMBERED_NOTE = re.compile(r"^-\s+")
_FOOTNOTE_MARKER = re.compile(r"^\d{1,3}(?:\s+\d{1,3})*$")
_ARTICLE_HEADING = re.compile(r"^(?:المادة|Article)\s+\S+$")
_MULTI_SPACE = re.compile(r"\s{2,}")
_SPACE_BEFORE_STOP = re.compile(r"\s+([.,،])")
_ALEFS = frozenset("اأإآ")
_LAM = "ل"
_RTL = frozenset({"R", "AL"})
_NUMBER_SEPARATORS = frozenset(".,/:-")


@dataclass(frozen=True)
class Glyph:
    """One glyph of the text layer: its character, horizontal extent, baseline and size."""

    text: str
    x0: float
    x1: float
    baseline: float
    size: float

    @property
    def zero_width(self) -> bool:
        """True for glyphs with no width, such as the alef of a lam-alef ligature."""
        return self.x1 - self.x0 < _ZERO_WIDTH


@dataclass
class _Row:
    baseline: float
    glyphs: list[Glyph] = field(default_factory=list)

    @property
    def size(self) -> float:
        """Dominant font size of the row, weighted by glyph count."""
        return Counter(round(g.size, 1) for g in self.glyphs).most_common(1)[0][0]


@dataclass(frozen=True)
class Footnote:
    """A footnote printed at the bottom of a page.

    Attributes:
        number: The footnote number as printed, or None when the source prints none.
        text: The note text, without its number.
    """

    number: str | None
    text: str
    continues_previous: bool = False


@dataclass(frozen=True)
class PageText:
    """Extracted text of one PDF page, in logical (reading) order.

    Attributes:
        page: 1-based page number in the PDF.
        lines: Body text lines, top to bottom, without footnotes or page numbers.
        markers: For each line, the footnote numbers whose superscript marker it carries.
        footnotes: Footnotes printed on the page.
        ocr: True if the text came from OCR because the page had no text layer.
        line_sizes: For each line, its dominant font size (0 when unknown, e.g. OCR).
        line_extents: For each line, its left and right x coordinates (points).
        width: Page width in points (0 when unknown).
        body_size: The document's body font size.

    The layout fields only feed heading detection (:mod:`~.articles`); they never change
    the text.
    """

    page: int
    lines: list[str]
    markers: list[tuple[str, ...]]
    footnotes: list[Footnote]
    ocr: bool = False
    line_sizes: list[float] = field(default_factory=list)
    line_extents: list[tuple[float, float]] = field(default_factory=list)
    width: float = 0.0
    body_size: float = 0.0


def extract_pages(path: Path, language: Language) -> list[PageText]:
    """Extract the text of every page of a PDF.

    Args:
        path: The PDF file.
        language: Language of the document; Arabic enables visual-to-logical reordering.

    Returns:
        One :class:`PageText` per page, in page order.

    Raises:
        morocco_legal_rag.ingest.ocr.OcrUnavailableError: If a page needs OCR and Tesseract
            or its language data is missing.
    """
    doc = pymupdf.Document(path)
    try:
        pages = [doc.load_page(i) for i in range(doc.page_count)]
        glyphs = [_page_glyphs(page) for page in pages]
        body_size = _body_font_size(glyphs)
        result = []
        for number, (page, page_glyphs) in enumerate(zip(pages, glyphs, strict=True), start=1):
            if sum(not g.text.isspace() for g in page_glyphs) < MIN_TEXT_LAYER_CHARS:
                log.info("%s page %d has no text layer: running OCR", path.name, number)
                lines = ocr.ocr_page(page, language)
                result.append(PageText(number, lines, [() for _ in lines], footnotes=[], ocr=True))
            else:
                result.append(
                    page_from_glyphs(
                        page_glyphs, number, language, body_size, width=page.rect.width
                    )
                )
    finally:
        doc.close()
    _join_continued_footnotes(result)
    ocr_pages = [p.page for p in result if p.ocr]
    if ocr_pages:
        log.info("%s: OCR used on %d page(s): %s", path.name, len(ocr_pages), ocr_pages)
    return result


def _page_glyphs(page: pymupdf.Page) -> list[Glyph]:
    raw: dict[str, Any] = page.get_text("rawdict")
    glyphs = [
        Glyph(ch["c"], ch["bbox"][0], ch["bbox"][2], ch["origin"][1], span["size"])
        for block in raw["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
        for ch in span["chars"]
    ]
    return drop_overprints(glyphs)


def drop_overprints(glyphs: list[Glyph]) -> list[Glyph]:
    """Remove fake-bold overprints, keeping content-stream order.

    Some headings are made bold by drawing the same text twice with a small offset. A glyph
    is dropped when the same character was already drawn less than a point away.
    Zero-width glyphs (the alef of a lam-alef ligature) are only compared with each other,
    because such an alef sits exactly where a neighbouring ordinary alef starts.
    """
    kept: list[Glyph] = []
    seen: dict[tuple[str, bool], list[tuple[float, float]]] = {}
    for glyph in glyphs:
        if not glyph.text.isspace():
            positions = seen.setdefault((glyph.text, glyph.zero_width), [])
            if any(
                abs(x - glyph.x0) < _DUPLICATE_OFFSET
                and abs(y - glyph.baseline) < _DUPLICATE_OFFSET
                for x, y in positions
            ):
                continue
            positions.append((glyph.x0, glyph.baseline))
        kept.append(glyph)
    return kept


def _body_font_size(pages: list[list[Glyph]]) -> float:
    """Most common font size over all non-space glyphs of the document."""
    sizes: Counter[float] = Counter(
        round(g.size, 1) for page in pages for g in page if not g.text.isspace()
    )
    return sizes.most_common(1)[0][0] if sizes else 0.0


def _rows(glyphs: Iterable[Glyph]) -> list[_Row]:
    """Group glyphs into lines by baseline, top to bottom."""
    rows: list[_Row] = []
    for glyph in sorted(glyphs, key=lambda g: g.baseline):
        if rows and glyph.baseline - rows[-1].baseline <= _SAME_LINE_TOLERANCE:
            rows[-1].glyphs.append(glyph)
        else:
            rows.append(_Row(glyph.baseline, [glyph]))
    return rows


def page_from_glyphs(
    stream: list[Glyph], number: int, language: Language, body_size: float, width: float = 0.0
) -> PageText:
    """Build a page's text from its glyphs.

    Args:
        stream: The page's glyphs in content-stream order (needed for ligature repair).
        number: 1-based page number.
        language: Language of the page.
        body_size: The document's body font size, to tell notes and markers from body text.
        width: Page width in points, recorded for heading detection.

    Returns:
        The page text.
    """
    small = _SMALL_TYPE_RATIO * body_size
    rows: list[tuple[_Row, str]] = []
    for row in _rows(stream):
        text = row_text(row.glyphs, stream, language)
        if text and not _PAGE_NUMBER.match(text):
            rows.append((row, text))
    last_body = max((r.baseline for r, _ in rows if r.size >= small), default=float("inf"))

    lines: list[str] = []
    markers: list[tuple[str, ...]] = []
    sizes: list[float] = []
    extents: list[tuple[float, float]] = []
    pending: list[str] = []  # markers seen above the next body line
    notes: list[list[str]] = []

    def keep(row: _Row, text: str) -> None:
        nonlocal pending
        lines.append(text)
        markers.append(tuple(pending))
        pending = []
        sizes.append(row.size)
        extents.append(
            (round(min(g.x0 for g in row.glyphs), 1), round(max(g.x1 for g in row.glyphs), 1))
        )

    for row, text in rows:
        if row.size >= small or _ARTICLE_HEADING.match(text):
            # Some headings are typeset in small type in the source: never treat them as notes.
            keep(row, text)
        elif row.baseline > last_body:  # footnote area below the body
            if not notes or _starts_note(text, notes[-1][0]):
                notes.append([text])
            else:
                notes[-1].append(text)
        elif _FOOTNOTE_MARKER.match(text):
            pending.extend(text.split())  # superscript marker: belongs to the line below
        else:
            keep(row, text)  # small type inside the body that is not a marker
    if pending and markers:
        markers[-1] = (*markers[-1], *pending)
    return PageText(
        number,
        lines,
        markers,
        [_footnote(n) for n in notes],
        line_sizes=sizes,
        line_extents=extents,
        width=round(width, 1),
        body_size=body_size,
    )


def _starts_note(text: str, previous_note: str) -> bool:
    """True if ``text`` starts a new footnote rather than continuing ``previous_note``.

    A numbered line starts a note only if its number follows the previous one, so that a
    continuation line beginning with a number (such as a year) stays in the current note.
    An unnumbered "- ..." line always starts a note.
    """
    if _UNNUMBERED_NOTE.match(text):
        return True
    current = _NOTE_NUMBER.match(text)
    if current is None:
        return False
    previous = _NOTE_NUMBER.match(previous_note)
    return previous is None or int(current[1]) == int(previous[1]) + 1


def _footnote(parts: list[str]) -> Footnote:
    text = " ".join(parts)
    if match := _NOTE_NUMBER.match(text):
        return Footnote(match[1], text[match.end() :].strip())
    if _UNNUMBERED_NOTE.match(text):
        return Footnote(None, _UNNUMBERED_NOTE.sub("", text).strip())
    return Footnote(None, text.strip(), continues_previous=True)


def _join_continued_footnotes(pages: list[PageText]) -> None:
    """Append a footnote that starts mid-sentence to the last footnote of the page before."""
    for previous, page in pairwise(pages):
        if page.footnotes and page.footnotes[0].continues_previous and previous.footnotes:
            last = previous.footnotes[-1]
            previous.footnotes[-1] = Footnote(last.number, f"{last.text} {page.footnotes[0].text}")
            del page.footnotes[0]


def row_text(glyphs: list[Glyph], stream: list[Glyph], language: Language) -> str:
    """Text of one line, in logical order.

    Args:
        glyphs: The glyphs of the line.
        stream: All glyphs of the page in content-stream order.
        language: Language of the line.

    Returns:
        The line text, NFKC-normalised and stripped.
    """
    units = _units(glyphs, stream, keep_spaces=language is not Language.AR)
    units.sort(key=lambda u: (u[0] + u[1]) / 2)  # visual order, left to right
    pieces: list[str] = []
    prev_x1: float | None = None
    for x0, x1, text, size in units:
        if prev_x1 is not None and x0 - prev_x1 > _WORD_GAP_EM * size:
            pieces.append(" ")
        pieces.append(text)
        prev_x1 = x1 if prev_x1 is None else max(x1, prev_x1)
    visual = _MULTI_SPACE.sub(" ", "".join(pieces))
    logical = visual_to_logical(visual) if language is Language.AR else visual
    # A removed footnote marker leaves a gap before the following full stop or comma.
    return _SPACE_BEFORE_STOP.sub(r"\1", unicodedata.normalize("NFKC", logical)).strip()


def _units(
    glyphs: list[Glyph], stream: list[Glyph], *, keep_spaces: bool
) -> list[tuple[float, float, str, float]]:
    """Turn a line's glyphs into positioned text units, repairing lam-alef ligatures."""
    in_row = {id(g) for g in glyphs}
    units: list[tuple[float, float, str, float]] = []
    used: set[int] = set()
    for i, g in enumerate(stream):
        if id(g) not in in_row or id(g) in used or (g.text.isspace() and not keep_spaces):
            continue
        lam = _ligature_lam(stream, i) if g.text in _ALEFS else None
        if lam is not None:
            # Visual order (alef left of lam); the right-to-left reversal yields lam + alef.
            units.append((lam.x0, lam.x1, g.text + _LAM, lam.size))
            used.add(id(lam))
        elif g.text == _LAM and _is_ligature_lam(stream, i):
            continue  # emitted together with its alef
        else:
            units.append((g.x0, g.x1, g.text, g.size))
    return units


def _ligature_pair(alef: Glyph, lam: Glyph) -> bool:
    """A zero-width alef on the right edge of a lam: one lam-alef ligature glyph."""
    return (
        alef.text in _ALEFS
        and lam.text == _LAM
        and alef.zero_width
        and abs(lam.x1 - alef.x0) < 0.5
        and abs(lam.baseline - alef.baseline) < 0.5
    )


def _ligature_lam(stream: list[Glyph], i: int) -> Glyph | None:
    for j in (i + 1, i - 1):
        if 0 <= j < len(stream) and _ligature_pair(stream[i], stream[j]):
            return stream[j]
    return None


def _is_ligature_lam(stream: list[Glyph], i: int) -> bool:
    return any(
        0 <= j < len(stream) and _ligature_pair(stream[j], stream[i]) for j in (i - 1, i + 1)
    )


def _bidi(ch: str) -> str:
    return "EN" if ch.isdigit() else unicodedata.bidirectional(ch)


def _ltr_run_end(visual: str, i: int) -> int:
    """End of the left-to-right run starting at ``visual[i]``, a Latin letter or a digit.

    Simplified Unicode bidi rules for a right-to-left line:

    * Latin text: spaces and punctuation between Latin letters or digits stay inside the run,
      and digits after Latin letters join it ("Article 5").
    * Numbers: a single separator between digits joins them ("19.12", "1.16.21"); spaces and
      brackets between two numbers take the right-to-left direction ("1437 (10").
    """
    n = len(visual)
    latin = _bidi(visual[i]) == "L"
    end = j = i + 1
    while j < n:
        kind = _bidi(visual[j])
        if kind in _RTL:
            break
        if kind == "L" or (kind == "EN" and latin):
            latin = True
            end = j + 1
        elif kind == "EN":
            end = j + 1
        elif not latin:
            if visual[j] in _NUMBER_SEPARATORS and j + 1 < n and _bidi(visual[j + 1]) == "EN":
                end = j + 2
                j += 2
                continue
            break
        j += 1
    return end


def visual_to_logical(visual: str) -> str:
    """Reorder a right-to-left line from visual (left-to-right glyph) order to logical order.

    Left-to-right runs (see :func:`_ltr_run_end`) keep their order; everything else is
    reversed. Brackets are not mirrored: the official PDFs already store them in logical form.

    Args:
        visual: The line's characters as they appear from left to right on the page.

    Returns:
        The line in logical order, as it is stored and read.
    """
    runs: list[str] = []
    i = 0
    while i < len(visual):
        if _bidi(visual[i]) in {"L", "EN"}:
            end = _ltr_run_end(visual, i)
            runs.append(visual[i:end])
            i = end
        else:
            runs.append(visual[i])
            i += 1
    return "".join(reversed(runs))
