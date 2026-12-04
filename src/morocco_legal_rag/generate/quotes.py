"""Find a quote in a chunk on normalised text, and return the original printed span.

Normalisation is the search folding of :func:`~morocco_legal_rag.ingest.normalize.search_text`
(Arabic: diacritics and tatweel removed, alef variants, ى and ة folded; French: casefold)
plus whitespace collapsing. Both operate character by character, so every normalised
character maps back to an original offset and a match can be shown as printed.

A quote that ends with a colon (":", or "؛" in Arabic) announces a list: on its own it says
"the trial period is set at:" and nothing more. :func:`through_list` extends such a span to
the list items that follow it, still an exact slice of the chunk.
"""

from __future__ import annotations

import re

from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import Language

LIST_MAX_WORDS = 150  # a quote with its list stops at the last whole item within this

# "- item", "• item", "1. item", "1) item", "a) item", "أ) item", "أ- item"
_DASH_ITEM = re.compile(r"[-–—•*]\s")  # noqa: RUF001 (hyphen, en and em dash, bullet)
_NUMBER_ITEM = re.compile(r"\(?[0-9٠-٩]{1,3}\s?[.)\-]\s")  # noqa: RUF001 (Western or Arabic-Indic)
_LETTER_ITEM = re.compile(r"\(?[a-zA-Zء-ي][.)\-]\s")
_LEAD_ENDS = (":", "؛")


def _item_kind(line: str) -> str | None:
    """The marker kind of a list item line: dash, number or letter; None for prose."""
    stripped = line.lstrip()
    for kind, pattern in (
        ("dash", _DASH_ITEM),
        ("number", _NUMBER_ITEM),
        ("letter", _LETTER_ITEM),
    ):
        if pattern.match(stripped):
            return kind
    return None


def through_list(text: str, end: int, start: int = 0) -> tuple[int, bool]:
    """Extend the span ``text[start:end]`` through the list its lead sentence announces.

    The span must end with ":" or "؛" at the end of its line, and the next line must be a
    list item. Items are taken while they keep the first item's marker kind (so a numbered
    paragraph "2." after a dash list ends it, but the nested dashes of article 39 do not),
    as whole items, up to :data:`LIST_MAX_WORDS` words for the whole span.

    Returns:
        The new end offset (``end`` when there is no list) and whether items were left out.
    """
    if not text[start:end].rstrip().endswith(_LEAD_ENDS):
        return end, False
    newline = text.find("\n", end)
    if newline < 0 or text[end:newline].strip():
        return end, False  # the sentence goes on after the colon on the same line
    words = len(text[start:end].split())
    new_end, kind, position = end, None, newline + 1
    while position < len(text):
        line_end = text.find("\n", position)
        line_end = len(text) if line_end < 0 else line_end
        line = text[position:line_end]
        line_kind = _item_kind(line)
        if line_kind is None or (kind is not None and line_kind != kind):
            break
        if words + len(line.split()) > LIST_MAX_WORDS:
            return new_end, True
        kind, words, new_end = line_kind, words + len(line.split()), line_end
        position = line_end + 1
    return new_end, False


def normalize_with_offsets(text: str, language: Language) -> tuple[str, list[int]]:
    """Normalise ``text`` and give, for each normalised character, its original offset.

    Leading and trailing whitespace is dropped and inner runs become one space.
    """
    chars: list[str] = []
    offsets: list[int] = []
    for index, char in enumerate(text):
        if char.isspace():
            if chars and chars[-1] != " ":
                chars.append(" ")
                offsets.append(index)
            continue
        for folded in search_text(char, language):
            chars.append(folded)
            offsets.append(index)
    if chars and chars[-1] == " ":
        chars.pop()
        offsets.pop()
    return "".join(chars), offsets


def normalize(text: str, language: Language) -> str:
    """Normalised form of ``text`` (see the module docstring)."""
    return normalize_with_offsets(text, language)[0]


def find_quote(quote: str, text: str, language: Language) -> str | None:
    """The original span of ``text`` that matches ``quote`` once both are normalised.

    Args:
        quote: The quote as written by the model.
        text: The chunk's printed text.
        language: The chunk's language.

    Returns:
        The matching span exactly as printed (diacritics, spacing and case included), or
        None if the quote is not in the text.
    """
    span = find_quote_span(quote, text, language)
    return None if span is None else text[span[0] : span[1]]


def find_quote_span(quote: str, text: str, language: Language) -> tuple[int, int] | None:
    """Start and end offsets in ``text`` of the span :func:`find_quote` returns."""
    wanted = normalize(quote, language)
    if not wanted:
        return None
    haystack, offsets = normalize_with_offsets(text, language)
    start = haystack.find(wanted)
    if start < 0:
        return None
    end = start + len(wanted) - 1
    original_end = offsets[end] + 1
    # Keep combining marks (diacritics) that follow the last matched letter.
    while original_end < len(text) and not search_text(text[original_end], language):
        if text[original_end].isspace():
            break
        original_end += 1
    return offsets[start], original_end
