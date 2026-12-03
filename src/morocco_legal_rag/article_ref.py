"""Article numbers and IDs: one canonical form, and a parser for article references.

Canonical number: ASCII digits, an optional sub-number and an optional ``bis``, ``ter`` or
``quater``, joined by hyphens: "16", "16-bis", "2-12", "2-12-bis". The Arabic "مكرر" /
"مكررة" is ``bis``; "الأولى" and "premier" / "1er" are ``1``; "2.1" and "2 - 1" are "2-1".
Arabic and French versions of the same article share this form, which is also what chunk
IDs (``…:art-16-bis:p01``), the ``article_number`` metadata and lookups use.

Article ID: the law-qualified key ``{law_id}:{number}`` ("code-du-travail:39"), used by the
golden set, the smoke set and the evaluation, since several laws have an article 39.

:func:`find_article_refs` finds references such as "article 39", "art. 16 bis",
"المادة 39", "الفصل ٣٩" or "للمادة 16 مكرر" in a query, so that retrieval can resolve them
by metadata instead of by semantic search. "الفصل" is included because older Moroccan
codes (e.g. the Dahir des obligations et contrats) number their articles as fuṣūl.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "0123456789" * 2)
_SUFFIXES = {
    "bis": "bis",
    "ter": "ter",
    "quater": "quater",
    "مكرر": "bis",
    "مكررة": "bis",
}
_FIRST = {"premier", "première", "1er", "الأولى", "الاولى", "الأول", "الاول"}

_DIGIT_RUN = r"(?:\d+|[\u0660-\u0669]+|[\u06f0-\u06f9]+)"  # Western, Arabic-Indic, Persian
_NUM = rf"(?:{_DIGIT_RUN}(?:-{_DIGIT_RUN})?)"  # with a sub-number: "2-12" (DOC)
_CANONICAL = re.compile(r"(\d+)(?:\s*[-.\u2010\u2013]\s*(\d+))?(?:\s*-?\s*([^\d\s.-]\S*))?")
_SUFFIX = r"(?:\s*(?:bis|ter|quater|مكررة|مكرر)\b)?"

# French: "article 39", "art. 16 bis", "articles 39, 40 et 41", "l'article premier".
_FR = re.compile(
    rf"\b(?:articles?|arts?\.?)\s*(?P<list>(?:{_NUM}|premier|1er){_SUFFIX}"
    rf"(?:\s*(?:,|et|&)\s*{_NUM}{_SUFFIX})*)",
    re.IGNORECASE,
)
# Arabic: المادة / مادة / المواد / المادتين / الفصل / فصل, with clitics و ف ب ك ل.
_AR_KEYWORD = r"(?:[وف]?(?:[بك]?ال|لل)?(?:مادة|ماده|مادتين|مادتان|مواد|فصل|فصول|فصلين))"
_AR = re.compile(
    rf"(?<![\w]){_AR_KEYWORD}\s*(?P<list>(?:{_NUM}|الأولى|الاولى){_SUFFIX}"
    rf"(?:\s*(?:،|,|و)\s*{_NUM}{_SUFFIX})*)"
)
_ITEM = re.compile(
    rf"(?P<num>{_NUM}|premier|1er|الأولى|الاولى)(?P<suffix>{_SUFFIX})", re.IGNORECASE
)


@dataclass(frozen=True)
class ArticleRef:
    """An article reference found in a query.

    Attributes:
        number: The canonical article number, e.g. "39" or "16-bis".
        start: Start offset of the whole reference in the query.
        end: End offset of the whole reference in the query.
    """

    number: str
    start: int
    end: int


def canonical_article_number(raw: str) -> str:
    """Return the canonical form of an article number.

    Args:
        raw: As printed or typed: "16 bis", "١٦ مكرر", "premier", "الأولى", "2-12", "2.1",
            or already canonical ("16-bis").

    Returns:
        Hyphen-joined parts: "16", "16-bis", "2-12", "2-12-bis".

    Raises:
        ValueError: If ``raw`` is not an article number.
    """
    text = " ".join(raw.translate(_DIGITS).split()).strip()
    if text.casefold() in _FIRST:
        return "1"
    match = _CANONICAL.fullmatch(text)
    if match is None:
        msg = f"not an article number: {raw!r}"
        raise ValueError(msg)
    parts = [str(int(match[1]))]
    if match[2] is not None:
        parts.append(str(int(match[2])))
    if match[3] is not None:
        suffix = _SUFFIXES.get(match[3].casefold())
        if suffix is None:
            msg = f"unknown article suffix in {raw!r}"
            raise ValueError(msg)
        parts.append(suffix)
    return "-".join(parts)


def article_key(law_id: str, number: str) -> str:
    """The law-qualified article ID, e.g. ``code-du-travail:16-bis``."""
    return f"{law_id}:{canonical_article_number(number)}"


def split_article_key(key: str) -> tuple[str, str]:
    """``(law_id, canonical number)`` of an article ID such as "code-du-travail:39".

    Raises:
        ValueError: If ``key`` has no law id.
    """
    law_id, sep, number = key.rpartition(":")
    if not sep or not law_id:
        msg = f"not a law-qualified article ID (law_id:number): {key!r}"
        raise ValueError(msg)
    return law_id, canonical_article_number(number)


def chunk_article_key(chunk_id: str) -> str:
    """The article ID of a chunk (``code-du-travail:fr:art-16-bis:p01`` → ``…:16-bis``)."""
    law_id = chunk_id.split(":", 1)[0]
    number = chunk_id.split(":art-", 1)[1].rsplit(":p", 1)[0]
    return f"{law_id}:{number}"


def find_article_refs(query: str) -> list[ArticleRef]:
    """Find article references in a French or Arabic query.

    Args:
        query: The user's question, in any mix of French, Arabic and digits.

    Returns:
        The references in order of appearance, one per article number ("المادتين 32 و256"
        gives two). Bare numbers without an article keyword are ignored.
    """
    refs: list[ArticleRef] = []
    for pattern in (_FR, _AR):
        for match in pattern.finditer(query):
            for item in _ITEM.finditer(match["list"]):
                raw = item["num"] + (" " + item["suffix"].strip() if item["suffix"] else "")
                refs.append(ArticleRef(canonical_article_number(raw), match.start(), match.end()))
    refs.sort(key=lambda r: r.start)
    return list(dict.fromkeys(refs))
