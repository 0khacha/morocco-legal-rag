"""Text cleaning (for the stored text) and folding (for the separate search field).

:func:`clean_text` only repairs extraction artefacts. Letters, diacritics, tatweel, digits
and punctuation are kept exactly as in the source, so the stored ``text`` can be quoted.

* Unicode NFKC, which folds Arabic presentation forms (common in PDF text layers) and
  Latin ligatures such as "ﬁ" back to ordinary letters.
* Zero-width and directional-mark characters are removed.
* Symbol-font bullets (private-use code points) at the start of a line become "- ";
  any other private-use character is removed.
* French: a line break right after a hyphen is removed, so "dommages-" at the end of a
  line followed by "intérêts" becomes "dommages-intérêts". In these texts line-end
  hyphens are compound words, not typesetting breaks, so the hyphen is kept.
* Whitespace: runs of spaces collapsed, lines stripped, at most one blank line kept.

:func:`search_text` folds the cleaned text for matching, and is stored in its own field:

* Arabic: tatweel removed, diacritics (harakat, shadda, sukun, superscript alef) removed,
  alef variants أ إ آ ٱ → ا, ى → ي, ة → ه, Eastern Arabic digits → ASCII digits.
* French: case-folded.
"""

from __future__ import annotations

import re
import unicodedata

from morocco_legal_rag.schemas import Language

_INVISIBLE = dict.fromkeys(
    map(
        ord,
        "\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\ufeff",
    )
)
_SPACES = re.compile(r"[ \t\u00a0\u2000-\u200a\u202f\u205f\u3000]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")
_FR_HYPHEN_BREAK = re.compile(r"(\w)-\n(\w)")
_PUA = "\ue000-\uf8ff"
_PUA_BULLET = re.compile(rf"^[{_PUA}]+\s*", re.MULTILINE)
_PUA_ANY = re.compile(rf"[{_PUA}]")

TATWEEL = "\u0640"
ARABIC_DIACRITICS = re.compile("[\u064b-\u065f\u0670\u06d6-\u06ed]")
_AR_FOLD = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
        TATWEEL: None,
        **{chr(0x0660 + i): str(i) for i in range(10)},
        **{chr(0x06F0 + i): str(i) for i in range(10)},
    }
)


def clean_text(text: str, language: Language) -> str:
    """Repair extraction artefacts without changing the wording.

    Args:
        text: Raw text from a PDF text layer or from OCR.
        language: Language of the text; selects the language-specific steps.

    Returns:
        The cleaned text, with lines stripped and no leading or trailing blank lines.
    """
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE)
    text = _PUA_ANY.sub("", _PUA_BULLET.sub("- ", text))
    if language is Language.FR:
        text = _FR_HYPHEN_BREAK.sub(r"\1-\2", text)
    lines = (_SPACES.sub(" ", line).strip() for line in text.splitlines())
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def search_text(text: str, language: Language) -> str:
    """Fold cleaned text for search. Never use the result as the quotable text.

    Args:
        text: Text already passed through :func:`clean_text`.
        language: Language of the text.

    Returns:
        The folded text.
    """
    if language is Language.AR:
        return ARABIC_DIACRITICS.sub("", text).translate(_AR_FOLD)
    return text.casefold()
