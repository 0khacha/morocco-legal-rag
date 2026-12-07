from __future__ import annotations

import json
from dataclasses import replace

import pytest
from test_generate import HOURS_AR, HOURS_FR, excerpts

from morocco_legal_rag.generate.enforce import check_output
from morocco_legal_rag.generate.numbers import dual_two, law_numbers, numbers_in
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("44 heures par semaine", {44}),
        ("2 288 heures", {2288}),
        ("1,5 jour", {1.5}),
        ("quarante-quatre heures", {44}),
        ("vingt et un jours", {21}),
        ("quatre-vingt-dix jours", {90}),
        ("deux cent cinquante dirhams", {250}),
        ("dix-neuf ans", {19}),
        ("أربع وأربعين ساعة", {44}),
        ("ستة وعشرون يوما", {26}),
        ("اثني عشر يوم شغل", {12}),
        ("سنهم الثامنة عشرة", {18}),
        ("خمس عشرة سنة", {15}),
        ("ثَلاثُونَ يَوْمًا", {30}),
        ("مائة وخمسون", {150}),
        ("ثلاثة آلاف درهم", {3000}),
        ("١٥ يوما", {15}),
        ("191 ساعة و208 ساعة", {191, 208}),
        # Not numbers: articles, "new", "anyone", duals, fractions in words.
        ("un contrat neuf pour une salariée", set()),
        ("لا يجوز لأحد", set()),
        ("مرة واحدة في الشهر", set()),  # "once" (g090: the quote says "مرة في الشهر")
        ("واحد وعشرون يوما", {21}),
        ("أحد عشر شهرا", {11}),
        ("يومان", set()),
        ("يوم ونصف يوم", set()),
    ],
)
def test_numbers_in(text: str, values: set[float]) -> None:
    assert numbers_in(text) == values


def test_an_arabic_dual_in_a_quote_states_two() -> None:
    assert dual_two("تقوم المحكمة بمحاولتين للصلح") == {2.0}
    assert dual_two("يجب أداء الأجر مرتين في الشهر") == {2.0}
    assert dual_two("مدة لا تتجاوز يومين") == {2.0}
    assert dual_two("حقوق العاملين في المقاولة") == set()  # a plural, not a dual
    raw = _answer(
        "En présence d'enfants, le tribunal fait deux tentatives de conciliation.",
        "وفي حالة وجود أطفال تقوم المحكمة بمحاولتين للصلح",
        "code-du-travail:ar:art-184:p01",
    )
    excerpt = excerpts()[1]
    arabic = [replace(excerpt, text="وفي حالة وجود أطفال تقوم المحكمة بمحاولتين للصلح.")]
    assert check_output(raw, arabic, Language.FR).ok


def test_law_numbers_are_identifiers() -> None:
    assert law_numbers("la loi n° 65.99 et 1,5 jour") == {65.99}


def _answer(text: str, quote: str, chunk: str = "code-du-travail:fr:art-184:p01") -> str:
    paragraph = {"text": text, "citations": [{"chunk_id": chunk, "quote": quote}]}
    return json.dumps({"refuse": False, "paragraphs": [paragraph]}, ensure_ascii=False)


def test_a_number_missing_from_the_quotes_is_a_violation() -> None:
    raw = _answer("La durée est de 44 heures, soit 2288 heures par an.", "44 heures par semaine")
    checked = check_output(raw, excerpts(), Language.FR)
    assert checked.violations == [
        "paragraph 1 states 2288, which its quotes do not: quote the passage that states it, "
        "or leave it out"
    ]


def test_a_number_in_words_matches_digits_and_article_numbers_are_allowed() -> None:
    raw = _answer(
        "Selon l'article 184, la durée est de quarante-quatre heures par semaine.",
        "44 heures par semaine",
    )
    assert check_output(raw, excerpts(), Language.FR).ok


def test_arabic_words_match_the_digits_of_the_quote() -> None:
    raw = _answer(
        "تحدد مدة الشغل في أربع وأربعين ساعة في الأسبوع.",
        "2288 ساعة في السنة أو 44 ساعة في الأسبوع",
        "code-du-travail:ar:art-184:p01",
    )
    assert check_output(raw, excerpts(), Language.AR).ok


def test_mock_style_paragraphs_pass() -> None:
    raw = _answer(f"Selon l'article 184 (Code du travail) : « {HOURS_FR} »", HOURS_FR)
    assert check_output(raw, excerpts(), Language.FR).ok
    raw = _answer(
        f"تنص المادة 184 من مدونة الشغل على ما يلي: «{HOURS_AR}»",
        HOURS_AR,
        "code-du-travail:ar:art-184:p01",
    )
    assert check_output(raw, excerpts(), Language.AR).ok
