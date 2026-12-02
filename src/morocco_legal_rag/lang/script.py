"""Which script a query is written in: decides which BM25 index(es) to search.

Arabic script (MSA or Darija) goes to the Arabic index, Latin script to the French one,
and a query with a real share of both (or of neither) to both.
"""

from __future__ import annotations

import unicodedata
from typing import Literal

Script = Literal["ar", "fr", "mixed"]

MIXED_SHARE = 0.2
"""A query is mixed when the minority script has at least this share of its letters."""


def _is_arabic(char: str) -> bool:
    return "\u0600" <= char <= "\u06ff" or "\u0750" <= char <= "\u077f"


def detect_script(query: str) -> Script:
    """Classify a query as Arabic-script, Latin-script or mixed.

    Args:
        query: The user's question.

    Returns:
        "ar", "fr" or "mixed". Digits and punctuation are ignored; a query with no letters
        at all is "mixed", so that both indexes are searched.
    """
    arabic = latin = 0
    for char in query:
        if not char.isalpha():
            continue
        if _is_arabic(char):
            arabic += 1
        elif "LATIN" in unicodedata.name(char, ""):
            latin += 1
    letters = arabic + latin
    if letters == 0 or min(arabic, latin) / letters >= MIXED_SHARE:
        return "mixed"
    return "ar" if arabic > latin else "fr"
