from __future__ import annotations

from pathlib import Path

import pytest

from morocco_legal_rag.evaluation.golden import load_golden
from morocco_legal_rag.lang.arabizi import analyze_arabizi, is_digit_word, tokens
from morocco_legal_rag.lang.darija import Lexicon, LexiconEntry, analyze

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]
USER_EXAMPLES = [
    "chhal dyal sa3at dyal lkhedma f simana?",
    "wach lpatron y9der yjrini bla sbab?",
    "bghit nt9ad m3a mrati",
    "fin kayn l9anon dyal lconge?",
]


def entry(darija: str, msa: str, arabizi: list[str], status: str = "reviewed") -> LexiconEntry:
    return LexiconEntry(
        darija=darija,
        msa=msa,
        fr="-",
        status="reviewed",
        arabizi=arabizi,
        arabizi_status=status,  # type: ignore[arg-type]
    )


def small(status: str = "reviewed") -> Lexicon:
    return Lexicon(
        entries=[
            entry("شحال", "كم", ["chhal", "ch7al"], status),
            entry("السوايع", "الساعات", ["sa3at"], status),
            entry("الخدمة", "الشغل", ["khedma"], status),
            entry("السيمانة", "الأسبوع", ["simana"], status),
            entry("الباطرون", "المشغل", ["patron"], status),
            entry("بلا سبب", "دون مبرر مقبول", ["bla sbab"], status),
        ]
    )


@pytest.fixture(scope="module")
def lexicon() -> Lexicon:
    return Lexicon.load(REPO / "data" / "lexicons" / "darija_msa.yaml")


@pytest.mark.parametrize("query", USER_EXAMPLES)
def test_the_user_examples_are_arabizi(query: str, lexicon: Lexicon) -> None:
    result = analyze(query, lexicon)
    assert result.is_arabizi
    assert result.is_darija  # answered in MSA, like Darija in Arabic script


def test_no_french_golden_question_is_arabizi(lexicon: Lexicon) -> None:
    golden = load_golden(REPO / "data" / "eval" / "golden.yaml")
    french = [e for e in golden.entries if e.language == "fr"]
    assert len(french) >= 70
    flagged = [e.id for e in french if analyze(e.question, lexicon).is_arabizi]
    assert flagged == []


def test_golden_arabizi_questions_are_detected(lexicon: Lexicon) -> None:
    golden = load_golden(REPO / "data" / "eval" / "golden.yaml")
    arabizi = [e for e in golden.entries if e.language == "arabizi"]
    assert len(arabizi) >= 15
    missed = [e.id for e in arabizi if not analyze(e.question, lexicon).is_arabizi]
    assert missed == []


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("sa3at", True),
        ("3lach", True),
        ("y9der", True),
        ("m3a", True),
        ("ch7al", True),
        ("21h", False),
        ("2eme", False),
        ("1er", False),
        ("8000dh", False),
        ("2026", False),
        ("cdi", False),
    ],
)
def test_digit_words(token: str, expected: bool) -> None:
    assert is_digit_word(token) is expected


@pytest.mark.parametrize(
    "query",
    [
        "Mon patron peut-il me licencier sans motif ?",
        "J'ai fait des heures sup entre 21h et 23h, combien en plus ?",
        "Quel est le préavis à la fin du contrat en CDI ?",
        "Le 2ème contrat de 8000dh est-il valable ?",
    ],
)
def test_french_with_loanwords_or_numbers_is_not_arabizi(query: str) -> None:
    assert not analyze_arabizi(query, small()).is_arabizi


def test_one_digit_word_alone_is_not_enough() -> None:
    assert not analyze_arabizi("Info sur l'article 3a ?", small()).is_arabizi
    assert analyze_arabizi("sa3at ch7al", small()).is_arabizi


def test_rewrite_uses_reviewed_variants_drops_markers_keeps_other_words() -> None:
    result = analyze_arabizi("chhal dyal sa3at dyal lkhedma f simana?", small())
    assert result.terms == ["شحال", "السوايع", "الخدمة", "السيمانة"]
    assert result.rewritten == "كم الساعات الشغل الأسبوع"
    result = analyze_arabizi("wach lpatron y9der yjrini bla sbab?", small())
    assert result.rewritten == "المشغل y9der yjrini دون مبرر مقبول"


def test_unreviewed_variants_detect_but_never_rewrite() -> None:
    result = analyze_arabizi("chhal dyal sa3at dyal lkhedma f simana?", small("unreviewed"))
    assert result.is_arabizi
    assert result.terms
    assert result.rewritten is None


def test_french_words_mixed_in_are_reported() -> None:
    result = analyze_arabizi("ch7al 3ndi dyal congé payé f l'année?", small())
    assert result.french_words == ["conge", "paye", "annee"]
    assert analyze_arabizi("wach lpatron y9der yjrini?", small()).french_words == []


def test_tokens_fold_accents_and_split_apostrophes() -> None:
    assert tokens("L'attestation, Congé!") == ["l", "attestation", "conge"]


def test_committed_variants_are_unique(lexicon: Lexicon) -> None:
    seen: dict[str, str] = {}
    clashes = []
    for e in lexicon.entries:
        for variant in e.arabizi:
            key = " ".join(tokens(variant))
            if key in seen and seen[key] != e.darija:
                clashes.append((variant, seen[key], e.darija))
            seen[key] = e.darija
    assert clashes == []


def test_arabizi_candidates_have_their_own_cache_key() -> None:
    from morocco_legal_rag.config import Settings
    from morocco_legal_rag.retrieve.cache import cache_key

    settings = Settings()
    query = "wach lpatron y9der yjrini bla sbab?"
    # Searched on both BM25 indexes now: candidates cached for French-only BM25 are stale.
    assert cache_key(query, settings, None, "d", arabizi=True) != cache_key(
        query, settings, None, "d"
    )
