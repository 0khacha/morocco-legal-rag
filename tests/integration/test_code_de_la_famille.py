"""Code de la famille on the real PDFs (skipped when they are not in data/raw/).

Pins the parse (400 articles in both languages, the article 15 flag) and the inheritance
shares of Livre VI: French fractions keep their order (9/27, never 27/9), and the Arabic
text keeps its shares in words.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from morocco_legal_rag.ingest.pipeline import LawIngest, ingest_law
from morocco_legal_rag.ingest.profile import load_profile
from morocco_legal_rag.manifest import load_manifest

REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "data" / "raw"
LAW = "code-de-la-famille"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (RAW / LAW / "ar.pdf").is_file() or not (RAW / LAW / "fr.pdf").is_file(),
        reason="the Code de la famille PDFs are not in data/raw/",
    ),
]


@pytest.fixture(scope="module")
def law() -> LawIngest:
    manifest = load_manifest(REPO / "data" / "manifest.yaml")
    entries = [d for d in manifest.documents if d.law_id == LAW]
    return ingest_law(LAW, entries, RAW, load_profile(REPO / "data" / "laws", LAW))


@pytest.fixture(scope="module")
def by_number(law: LawIngest) -> dict[str, object]:
    return {a.article_number: a for a in law.articles}


def test_400_articles_in_order_in_both_languages(law: LawIngest) -> None:
    assert [a.article_number for a in law.articles] == [str(n) for n in range(1, 401)]
    assert all(a.text_ar and a.text_fr for a in law.articles)
    assert law.articles[0].hierarchy_path_ar == ["باب تمهيدي: أحكام عامة"]


def test_only_article_15_may_have_an_outdated_french_text(law: LawIngest) -> None:
    flagged = [a.article_number for a in law.articles if a.fr_version_mismatch]
    assert flagged == ["15"]  # law 65.21 (2021), after the 2016 French consolidation


@pytest.mark.parametrize(
    ("number", "fractions"),
    [
        ("361", ["9/27", "6/27", "4/27", "8/27"]),
        ("367", ["3/8", "3/8", "2/8"]),
        ("368", ["16/27", "8/27", "3/27"]),
    ],
)
def test_french_shares_keep_their_fraction_order(
    by_number: dict[str, object], number: str, fractions: list[str]
) -> None:
    text = by_number[number].text_fr  # type: ignore[attr-defined]
    assert re.findall(r"\d+/\d+", text) == fractions


def test_no_fraction_is_reversed_anywhere(law: LawIngest) -> None:
    for article in law.articles:
        for text in (article.text_ar or "", article.text_fr or ""):
            for numerator, denominator in re.findall(r"(\d+)/(\d+)", text):
                assert int(numerator) < int(denominator), (article.article_number, text)


def test_arabic_shares_are_written_in_words(by_number: dict[str, object]) -> None:
    assert by_number["341"].text_ar == (  # type: ignore[attr-defined]
        "الفروض المقدرة ستة: النصف والربع والثمن والثلثان والثلث والسدس."
    )
    assert "للزوج النصف وللأخت النصف وللأم الثلث" in by_number["367"].text_ar  # type: ignore[attr-defined]
