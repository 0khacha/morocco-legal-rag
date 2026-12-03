"""Law 09-08 and decree 2-09-165 on the real PDFs (skipped when they are not in data/raw/).

Pins the boundary between the law's own articles and the decree excerpts its footnotes
quote: articles 1-67 in order in both languages, no excerpt heading or quote in any article
text, every rejected heading backed by at least two signals, and the decree links.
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

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not all(
            (RAW / f).is_file()
            for f in ("loi-09-08/ar.pdf", "loi-09-08/fr.pdf", "decret-2-09-165/ar.pdf")
        ),
        reason="the 09-08 and decree PDFs are not in data/raw/",
    ),
]


def _ingest(law_id: str) -> LawIngest:
    manifest = load_manifest(REPO / "data" / "manifest.yaml")
    entries = [d for d in manifest.documents if d.law_id == law_id]
    return ingest_law(law_id, entries, RAW, load_profile(REPO / "data" / "laws", law_id))


@pytest.fixture(scope="module")
def law() -> LawIngest:
    return _ingest("loi-09-08")


@pytest.fixture(scope="module")
def decree() -> LawIngest:
    return _ingest("decret-2-09-165")


def test_the_law_has_articles_1_to_67_in_order_in_both_languages(law: LawIngest) -> None:
    assert [a.article_number for a in law.articles] == [str(n) for n in range(1, 68)]
    assert all(a.text_ar and a.text_fr for a in law.articles)


def test_no_decree_excerpt_is_left_in_an_article(law: LawIngest) -> None:
    excerpt_heading = re.compile(r"^(?:Article\s+(?:\d+|premier)\s*:|المادة\s*\d+\s*:?)$")
    for article in law.articles:
        for text in (article.text_ar or "", article.text_fr or ""):
            assert not any(excerpt_heading.match(line) for line in text.split("\n")), (
                article.article_number
            )
    # Article 27 ends where the law's text ends, before the footnoted decree excerpts.
    assert "La Commission nationale de contrôle" not in (law.articles[26].text_fr or "")[-200:]


def test_every_rejected_heading_has_two_signals(law: LawIngest) -> None:
    rejected = law.rejected_headings
    assert {r["language"] for r in rejected} == {"ar", "fr"}
    assert sum(r["language"] == "ar" for r in rejected) == 37
    assert sum(r["language"] == "fr" for r in rejected) == 37
    assert all(len(r["signals"]) >= 2 for r in rejected)  # type: ignore[arg-type]


def test_articles_link_to_the_decree_and_notes_drop_the_excerpts(law: LawIngest) -> None:
    by_number = {a.article_number: a for a in law.articles}
    assert by_number["5"].related_ids == ["decret-2-09-165:34"]
    assert by_number["27"].related_ids == ["decret-2-09-165:1"]
    assert by_number["32"].related_ids == ["decret-2-09-165:2", "decret-2-09-165:3"]
    assert sum(bool(a.related_ids) for a in law.articles) == 16
    assert by_number["27"].notes_fr[0] == "Voir article premier du décret n° 2-09-165, précité."
    quoted = [n for a in law.articles for n in [*a.notes_ar, *a.notes_fr] if "«En application" in n]
    assert quoted == []


def test_the_decree_has_51_arabic_articles(decree: LawIngest) -> None:
    assert [a.article_number for a in decree.articles] == [str(n) for n in range(1, 52)]
    assert all(a.text_ar and a.text_fr is None for a in decree.articles)


def test_only_article_32_may_have_an_outdated_french_text(law: LawIngest) -> None:
    # Before the this_law rule, 37 and 49 were flagged by footnotes about other laws.
    flagged = {
        a.article_number: a.fr_mismatch_reasons for a in law.articles if a.fr_version_mismatch
    }
    assert list(flagged) == ["32"]
    assert "رئيس الحكومة" in flagged["32"][0]
