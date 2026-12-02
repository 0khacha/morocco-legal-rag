"""Tokenizers for the BM25 indexes (never applied to stored or quoted text).

Arabic: the search folding of :func:`~morocco_legal_rag.ingest.normalize.search_text`
(diacritics, tatweel, alef variants, ى → ي, ة → ه, Eastern digits), then, if enabled, a light
prefix strip: a leading clitic + article (``ال``, ``وال``, ``فال``, ``بال``, ``كال``, ``لل``,
``ولل``, ``فلل``) is removed when at least 3 letters remain, so "والعقد", "بالعقد" and "العقد"
all index as "عقد". No stemmer: suffixes and broken plurals are left alone.

French: casefold; if enabled, accents are folded, elisions split ("l'employeur" →
"employeur") and a small stopword list is dropped.
"""

from __future__ import annotations

import re
import unicodedata

from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import Language

# Longest first, so that "وال" wins over "ال". Written after search folding.
AR_PREFIXES: tuple[str, ...] = ("ولل", "فلل", "وال", "فال", "بال", "كال", "لل", "ال")
AR_MIN_STEM = 3

FR_ELISIONS: tuple[str, ...] = ("l", "d", "qu", "j", "n", "s", "c", "m", "t", "jusqu", "lorsqu")
FR_STOPWORDS: frozenset[str] = frozenset(
    [
        "a",
        "au",
        "aux",
        "avec",
        "ce",
        "ces",
        "cet",
        "cette",
        "dans",
        "de",
        "des",
        "du",
        "elle",
        "en",
        "et",
        "est",
        "il",
        "ils",
        "je",
        "la",
        "le",
        "les",
        "leur",
        "leurs",
        "lui",
        "mais",
        "me",
        "meme",
        "ne",
        "nous",
        "on",
        "ou",
        "par",
        "pas",
        "pour",
        "qu",
        "que",
        "quel",
        "quelle",
        "quels",
        "quelles",
        "qui",
        "sa",
        "se",
        "ses",
        "son",
        "sont",
        "sur",
        "ta",
        "te",
        "tes",
        "ton",
        "tu",
        "un",
        "une",
        "vos",
        "votre",
        "vous",
        "y",
        "etre",
        "avoir",
        "ete",
        "fait",
        "peut",
        "peuvent",
        "doit",
        "doivent",
        "selon",
        "cas",
        "tout",
        "toute",
        "tous",
        "toutes",
    ]
)

_AR_TOKEN = re.compile(r"[\u0621-\u064a0-9]+")
_FR_TOKEN = re.compile(r"[^\W_]+")
_APOSTROPHES = re.compile(r"[\u2019\u02bc']")


def strip_ar_prefix(token: str) -> str:
    """Remove one leading clitic + article if at least :data:`AR_MIN_STEM` letters remain."""
    for prefix in AR_PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= AR_MIN_STEM:
            return token[len(prefix) :]
    return token


def ar_tokens(text: str, *, strip_prefixes: bool = True) -> list[str]:
    """Arabic BM25 tokens of ``text`` (Arabic words and digits; Latin is ignored)."""
    tokens = _AR_TOKEN.findall(search_text(text, Language.AR))
    return [strip_ar_prefix(t) for t in tokens] if strip_prefixes else tokens


def fold_accents(text: str) -> str:
    """Remove combining marks: "élève" → "eleve"."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def fr_tokens(text: str, *, analyzer: bool = True) -> list[str]:
    """French BM25 tokens of ``text`` (letters and digits, any script)."""
    text = text.casefold()
    if not analyzer:
        return _FR_TOKEN.findall(text)
    text = fold_accents(_APOSTROPHES.sub("'", text))
    tokens: list[str] = []
    for word in re.split(r"[^\w']+", text):
        for piece in word.split("'"):
            if piece and piece not in FR_ELISIONS and piece not in FR_STOPWORDS:
                tokens += _FR_TOKEN.findall(piece)
    return [t for t in tokens if t not in FR_STOPWORDS]


def tokens_for(language: Language, text: str, *, ar_prefixes: bool, fr_analyzer: bool) -> list[str]:
    """BM25 tokens of ``text`` for the index of ``language``."""
    if language is Language.AR:
        return ar_tokens(text, strip_prefixes=ar_prefixes)
    return fr_tokens(text, analyzer=fr_analyzer)
