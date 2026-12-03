"""Find a quote in a chunk on normalised text, and return the original printed span.

Normalisation is the search folding of :func:`~morocco_legal_rag.ingest.normalize.search_text`
(Arabic: diacritics and tatweel removed, alef variants, ى and ة folded; French: casefold)
plus whitespace collapsing. Both operate character by character, so every normalised
character maps back to an original offset and a match can be shown as printed.
"""

from __future__ import annotations

from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import Language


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
    return text[offsets[start] : original_end]
