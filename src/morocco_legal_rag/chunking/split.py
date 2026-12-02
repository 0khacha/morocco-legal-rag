"""Split an article's text into parts that fit a word budget, at alinéa boundaries.

An article's ``text`` has one paragraph (alinéa or list item) per line. Rules:

1. An article within the budget is one part.
2. Otherwise consecutive paragraphs are packed greedily up to the budget. A paragraph is
   never cut, unless it alone exceeds the budget: then it is cut after sentence ends
   (``.``, ``;``, ``؛``, ``!``, ``?``), and a sentence still over budget is cut by words.
3. A part that starts inside a list gets the list's introduction (the last paragraph
   ending in ":" before the list) as ``lead_in``, for context. It is not part of ``text``.
4. :func:`split_aligned` splits two language versions with the same number of paragraphs
   at the same paragraph boundaries, so that part *n* of one is part *n* of the other.

Every part is an exact slice ``text[start:end]`` of the article text.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from morocco_legal_rag.ingest.articles import LIST_ITEM

DEFAULT_WORD_BUDGET = 250
_SENTENCE_END = re.compile(r"(?<=[.;؛!?])\s+")
_WORD = re.compile(r"\S+")

Size = Callable[[str], int]
"""Measures a piece of text: words by default, or model tokens."""


@dataclass(frozen=True)
class Part:
    """A contiguous span of an article's text.

    Attributes:
        start: Start offset in the article text.
        end: End offset (exclusive) in the article text.
        paragraph_start: Index of the first paragraph the span touches.
        paragraph_end: Index after the last paragraph the span touches.
        lead_in: The list introduction repeated for context, or None.
    """

    start: int
    end: int
    paragraph_start: int
    paragraph_end: int
    lead_in: str | None = None


@dataclass(frozen=True)
class _Unit:
    start: int
    end: int
    paragraph: int


def word_count(text: str) -> int:
    """Number of whitespace-separated words."""
    return len(text.split())


def paragraph_spans(text: str) -> list[tuple[int, int]]:
    """Character span of each line (paragraph) of ``text``."""
    spans = []
    offset = 0
    for line in text.split("\n"):
        spans.append((offset, offset + len(line)))
        offset += len(line) + 1
    return spans


def split_article(
    text: str, budget: int = DEFAULT_WORD_BUDGET, size: Size | None = None
) -> list[Part]:
    """Split one language version of an article.

    Args:
        text: The article text, one paragraph per line.
        budget: Maximum size per part.
        size: How to measure text (default: :func:`word_count`).

    Returns:
        The parts in order; one part if the article fits the budget.
    """
    size = size or word_count
    spans = paragraph_spans(text)
    if size(text) <= budget:
        return [Part(0, len(text), 0, len(spans))]
    units = [u for i, span in enumerate(spans) for u in _units(text, span, i, budget, size)]
    groups: list[list[_Unit]] = [[]]
    for unit in units:
        if groups[-1] and size(text[groups[-1][0].start : unit.end]) > budget:
            groups.append([])
        groups[-1].append(unit)
    parts = [Part(g[0].start, g[-1].end, g[0].paragraph, g[-1].paragraph + 1) for g in groups if g]
    return _with_lead_ins(text, parts)


def split_aligned(
    text_a: str, text_b: str, budget: int = DEFAULT_WORD_BUDGET, size: Size | None = None
) -> tuple[list[Part], list[Part]] | None:
    """Split two versions with the same paragraphs at the same paragraph boundaries.

    Args:
        text_a: One language version, one paragraph per line.
        text_b: The other language version.
        budget: Maximum size per part, applied to both.
        size: How to measure text (default: :func:`word_count`); paragraph sizes are summed.

    Returns:
        The parts of each version, with equal counts and equal paragraph ranges; or None when
        the versions differ in paragraph count or a single paragraph exceeds the budget (it
        would need a sentence-level cut, which cannot be aligned).
    """
    spans_a, spans_b = paragraph_spans(text_a), paragraph_spans(text_b)
    if len(spans_a) != len(spans_b):
        return None
    size = size or word_count
    if size(text_a) <= budget and size(text_b) <= budget:
        return [Part(0, len(text_a), 0, len(spans_a))], [Part(0, len(text_b), 0, len(spans_b))]
    words_a = [size(text_a[s:e]) for s, e in spans_a]
    words_b = [size(text_b[s:e]) for s, e in spans_b]
    if max(words_a) > budget or max(words_b) > budget:
        return None
    ranges: list[tuple[int, int]] = []
    first, total_a, total_b = 0, 0, 0
    for i, (wa, wb) in enumerate(zip(words_a, words_b, strict=True)):
        if i > first and (total_a + wa > budget or total_b + wb > budget):
            ranges.append((first, i))
            first, total_a, total_b = i, 0, 0
        total_a += wa
        total_b += wb
    ranges.append((first, len(spans_a)))

    def parts(text: str, spans: list[tuple[int, int]]) -> list[Part]:
        raw = [Part(spans[s][0], spans[e - 1][1], s, e) for s, e in ranges]
        return _with_lead_ins(text, raw)

    return parts(text_a, spans_a), parts(text_b, spans_b)


def _units(
    text: str, span: tuple[int, int], paragraph: int, budget: int, size: Size
) -> list[_Unit]:
    """A paragraph as one unit, or as sentence (then word) slices if it exceeds the budget."""
    start, end = span
    if size(text[start:end]) <= budget:
        return [_Unit(start, end, paragraph)]
    units: list[_Unit] = []
    cursor = start
    for match in _SENTENCE_END.finditer(text, start, end):
        units += _word_slices(text, cursor, match.start(), paragraph, budget, size)
        cursor = match.end()
    units += _word_slices(text, cursor, end, paragraph, budget, size)
    return units


def _word_slices(
    text: str, start: int, end: int, paragraph: int, budget: int, size: Size
) -> list[_Unit]:
    """Cut a span into runs of whole words, each as long as fits the budget."""
    if size(text[start:end]) <= budget:
        words = list(_WORD.finditer(text, start, end))
        return [_Unit(words[0].start(), words[-1].end(), paragraph)] if words else []
    units: list[_Unit] = []
    first = last = None
    for word in _WORD.finditer(text, start, end):
        if first is not None and last is not None and size(text[first : word.end()]) > budget:
            units.append(_Unit(first, last, paragraph))
            first = None
        if first is None:
            first = word.start()
        last = word.end()
    if first is not None and last is not None:
        units.append(_Unit(first, last, paragraph))
    return units


def _with_lead_ins(text: str, parts: list[Part]) -> list[Part]:
    """Give each later part that starts inside a list the introduction of that list."""
    lines = text.split("\n")
    result = []
    for index, part in enumerate(parts):
        lead_in = None
        first = part.paragraph_start
        if index > 0 and LIST_ITEM.match(lines[first]):
            j = first - 1
            while j >= 0 and LIST_ITEM.match(lines[j]):
                j -= 1
            if j >= 0 and lines[j].rstrip().endswith(":"):
                lead_in = lines[j]
        result.append(Part(part.start, part.end, part.paragraph_start, part.paragraph_end, lead_in))
    return result
