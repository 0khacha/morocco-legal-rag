from __future__ import annotations

import pytest

from morocco_legal_rag.article_ref import canonical_article_number, find_article_refs

pytestmark = pytest.mark.unit

AR_INDIC = "".join(chr(0x0660 + d) for d in range(10))  # Arabic-Indic digits 0-9
PERSIAN = "".join(chr(0x06F0 + d) for d in range(10))  # Extended Arabic-Indic digits 0-9


def numbers(query: str) -> list[str]:
    return [r.number for r in find_article_refs(query)]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Que dit l'article 39 ?", ["39"]),
        ("ARTICLE 39", ["39"]),
        ("art. 16 bis du code", ["16 bis"]),
        ("art 16bis", ["16 bis"]),
        ("arts. 12 ter", ["12 ter"]),
        ("articles 39, 40 et 41", ["39", "40", "41"]),
        ("l'article premier", ["1"]),
        ("Article 1er", ["1"]),
        ("ما تنص عليه المادة 39", ["39"]),
        ("مادة 39", ["39"]),
        ("الفصل 39 من قانون الالتزامات والعقود", ["39"]),
        ("للمادة 16 مكرر", ["16 bis"]),
        ("المادة 16 مكررة", ["16 bis"]),
        ("وبالمادة 12", ["12"]),
        ("المادتين 32 و256", ["32", "256"]),
        ("المواد 1، 2 و3", ["1", "2", "3"]),
        ("المادة الأولى", ["1"]),
        ("article 39 et المادة 40", ["39", "40"]),
    ],
)
def test_finds_references(query: str, expected: list[str]) -> None:
    assert numbers(query) == expected


def test_arabic_indic_and_persian_digits() -> None:
    assert numbers(f"المادة {AR_INDIC[3]}{AR_INDIC[9]}") == ["39"]
    assert numbers(f"الفصل {PERSIAN[1]}{PERSIAN[6]} مكرر") == ["16 bis"]


@pytest.mark.parametrize(
    "query",
    [
        "loi 65.99 de 2003",
        "bis 39",
        "le contrat de travail à durée déterminée",
        "partie 39",  # "art" inside a word is not the abbreviation
        "مدة 39 يوما",
        "مفصل 39",
    ],
)
def test_ignores_numbers_without_an_article_keyword(query: str) -> None:
    assert numbers(query) == []


def test_reference_offsets_cover_the_reference() -> None:
    query = "Selon l'article 39, que risque le salarié ?"
    (ref,) = find_article_refs(query)
    assert query[ref.start : ref.end] == "article 39"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("39", "39"),
        ("039", "39"),
        (" 16   bis ", "16 bis"),
        ("16 BIS", "16 bis"),
        (f"{AR_INDIC[1]}{AR_INDIC[6]} مكرر", "16 bis"),
        ("premier", "1"),
        ("Première", "1"),
        ("الأولى", "1"),
    ],
)
def test_canonical_article_number(raw: str, expected: str) -> None:
    assert canonical_article_number(raw) == expected


@pytest.mark.parametrize("raw", ["", "bis", "39 quinquies-x", "trente"])
def test_canonical_article_number_rejects_garbage(raw: str) -> None:
    with pytest.raises(ValueError, match="article"):
        canonical_article_number(raw)
