"""Corpus checks on extracted text, reported per law (``parse_report``).

:func:`isolated_arabic_letters` finds single Arabic letters standing alone, which is how a
letter split from its word by a stray space looks ("ا لتشفيرات"). Legitimate single letters
are not reported: the conjunction و, list markers ("أ)", "ب -"), lettered paragraphs named in
a reference ("الفقرة أ", "1 - ب", "البند ج"), and a preposition before a quotation
("اختصارا ب "اللجنة"").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_LETTER = re.compile(r"(?<![؀-ۿ])([ء-ي])(?![؀-ۿ])")
_MARKER_AFTER = re.compile(r"\s*[)\-–.]")
_QUOTE_AFTER = re.compile(r"\s*[\"«]")
_REFERENCE_BEFORE = re.compile(r"(?:(?:ال)?فقرة|البند|بند|\d+\s*[-–])\s*$")
_CONTEXT = 15


@dataclass(frozen=True)
class IsolatedLetter:
    """A single Arabic letter standing alone, with some text around it."""

    offset: int
    letter: str
    context: str


def isolated_arabic_letters(text: str) -> list[IsolatedLetter]:
    """Single Arabic letters that look split from their word (see the module docstring)."""
    found: list[IsolatedLetter] = []
    for match in _LETTER.finditer(text):
        letter = match.group(1)
        before, after = text[: match.start()], text[match.end() :]
        if (
            letter == "و"
            or _MARKER_AFTER.match(after)
            or _QUOTE_AFTER.match(after)
            or _REFERENCE_BEFORE.search(before)
        ):
            continue
        context = text[max(0, match.start() - _CONTEXT) : match.end() + _CONTEXT]
        found.append(IsolatedLetter(match.start(), letter, context.replace("\n", " ")))
    return found
