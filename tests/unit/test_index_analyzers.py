from __future__ import annotations

import pytest

from morocco_legal_rag.index.analyzers import (
    ar_tokens,
    fold_accents,
    fr_tokens,
    strip_ar_prefix,
    tokens_for,
)
from morocco_legal_rag.lang.script import detect_script
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "word",
    ["عقد", "العقد", "والعقد", "فالعقد", "بالعقد", "كالعقد", "للعقد", "وللعقد", "فللعقد"],
)
def test_clitic_and_article_prefixes_reduce_to_the_bare_word(word: str) -> None:
    assert ar_tokens(word) == ["عقد"]


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("الجر", "الجر"),  # only 2 letters would remain: kept
        ("وقت", "وقت"),  # a single clitic without the article is never stripped
        ("بيع", "بيع"),
        ("الأجيرة", "اجيره"),  # search folding first: أ → ا, ة → ه
    ],
)
def test_prefix_strip_needs_three_letters_and_the_article(word: str, expected: str) -> None:
    assert ar_tokens(word) == [expected]


def test_strip_ar_prefix_takes_the_longest_prefix() -> None:
    assert strip_ar_prefix("والشغل") == "شغل"


def test_arabic_without_prefix_stripping_keeps_folded_words() -> None:
    assert ar_tokens("والعقد المادة 39", strip_prefixes=False) == ["والعقد", "الماده", "39"]


def test_arabic_tokens_fold_diacritics_tatweel_and_digits() -> None:
    assert ar_tokens("الشُّغْـل ٣٩") == ["شغل", "39"]


def test_arabic_tokens_ignore_latin() -> None:
    assert ar_tokens("article 39 المادة") == ["39", "ماده"]


def test_french_analyzer_folds_accents_splits_elisions_and_drops_stopwords() -> None:
    text = "L'employeur doit rémunérer jusqu’à l’âge de quinze ans qu'il soit"
    assert fr_tokens(text) == ["employeur", "remunerer", "age", "quinze", "ans", "soit"]


def test_french_without_analyzer_only_lowercases() -> None:
    assert fr_tokens("L'Employeur de la Société", analyzer=False) == [
        "l",
        "employeur",
        "de",
        "la",
        "société",
    ]


def test_fold_accents() -> None:
    assert fold_accents("élève à Ça") == "eleve a Ca"


def test_tokens_for_routes_by_language() -> None:
    assert tokens_for(Language.AR, "والعقد", ar_prefixes=True, fr_analyzer=True) == ["عقد"]
    assert tokens_for(Language.FR, "Le Contrat", ar_prefixes=True, fr_analyzer=True) == ["contrat"]


@pytest.mark.parametrize(
    ("query", "script"),
    [
        ("Quelle est la durée du travail ?", "fr"),
        ("ما هي مدة الشغل؟", "ar"),
        ("شحال ديال السوايع ديال الخدمة فالسيمانة؟", "ar"),
        ("article 39", "fr"),
        ("المادة 39 du code du travail", "mixed"),
        ("39 ?", "mixed"),
        ("ما معنى CDI في مدونة الشغل؟", "ar"),  # a short Latin acronym stays minority
    ],
)
def test_detect_script(query: str, script: str) -> None:
    assert detect_script(query) == script
