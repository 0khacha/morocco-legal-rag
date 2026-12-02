"""Regression tests on the official Code du travail PDFs.

Each test runs twice:

* ``fixtures``: the page extracts committed in tests/fixtures/code-du-travail/ (always run,
  including in CI). They hold the test articles' pages with their original text layer;
  ``pages.json`` maps fixture pages back to source pages.
* ``full``: the complete PDFs in data/raw/ (not committed; skipped when absent).

Checks that need the whole document (article count, the full list of flagged articles)
only run on ``full``. Arabic checks compare Python strings, which are sequences of code
points in storage (logical) order, never what a terminal displays.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from morocco_legal_rag.ingest.pipeline import LawIngest, ingest_law, sha256_of
from morocco_legal_rag.manifest import load_manifest
from morocco_legal_rag.schemas import Article, Language

pytestmark = pytest.mark.integration

REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "data" / "raw"
FIXTURES = REPO / "tests" / "fixtures"
LAW = "code-du-travail"


@dataclass(frozen=True)
class Source:
    name: str
    ingest: LawIngest
    page_map: dict[Language, list[int]] | None  # fixture page -> source page; None if full

    @property
    def articles(self) -> dict[str, Article]:
        return {a.article_number: a for a in self.ingest.articles}

    def source_pages(self, language: Language, pages: tuple[int, int] | None) -> tuple[int, int]:
        assert pages is not None
        if self.page_map is None:
            return pages
        mapping = self.page_map[language]
        return mapping[pages[0] - 1], mapping[pages[1] - 1]


def _entries():
    manifest = load_manifest(REPO / "data" / "manifest.yaml")
    return [d for d in manifest.documents if d.law_id == LAW]


def _fixture_source() -> Source:
    folder = FIXTURES / LAW
    entries = [
        e.model_copy(
            update={
                "file": f"{LAW}/{e.language}.pdf",
                "sha256": sha256_of(folder / f"{e.language}.pdf"),
            }
        )
        for e in _entries()
    ]
    raw_map = json.loads((folder / "pages.json").read_text(encoding="utf-8"))
    page_map = {Language(k): v for k, v in raw_map.items()}
    return Source("fixtures", ingest_law(LAW, entries, FIXTURES), page_map)


def _full_source() -> Source:
    entries = _entries()
    missing = [e.file for e in entries if not (RAW / e.file).is_file()]
    if missing:
        pytest.skip(f"full Code du travail PDFs not downloaded (missing: {missing})")
    return Source("full", ingest_law(LAW, entries, RAW), None)


@pytest.fixture(scope="module", params=["fixtures", "full"])
def source(request: pytest.FixtureRequest) -> Source:
    return _fixture_source() if request.param == "fixtures" else _full_source()


@pytest.fixture(scope="module")
def full() -> Source:
    return _full_source()


def cps(text: str) -> list[int]:
    return [ord(c) for c in text]


def text_ar(source: Source, number: str) -> str:
    text = source.articles[number].text_ar
    assert text is not None
    return text


# --- logical order (run on fixtures and full) -------------------------------------------


def test_article_1_arabic_in_logical_order(source: Source) -> None:
    text = text_ar(source, "1")
    assert "تسري أحكام هذا القانون" in text
    # تسري = TEH, SEEN, REH, YEH: the first letter read is the first code point stored.
    assert cps(text[:4]) == [0x062A, 0x0633, 0x0631, 0x064A]
    assert "نوناقلا اذه ماكحأ يرست" not in text  # the visual-order (reversed) form


def test_article_6_arabic(source: Source) -> None:
    text = text_ar(source, "6")
    assert text.startswith("يعد أجيرا كل شخص")
    assert cps(text[:3]) == [0x064A, 0x0639, 0x062F]


def test_book_1_heading_in_logical_order(source: Source) -> None:
    heading = source.articles["16"].hierarchy_path_ar[0]
    assert heading.startswith("الكتاب الأول")
    assert cps(heading[:6]) == [0x0627, 0x0644, 0x0643, 0x062A, 0x0627, 0x0628]  # الكتاب
    assert source.articles["16"].hierarchy_path_fr[0].startswith("Livre premier")


def test_no_article_or_paragraph_starts_with_punctuation(source: Source) -> None:
    bad = [
        (a.article_number, line[:20])
        for a in source.articles.values()
        for line in (a.text_ar or "").splitlines()
        if line[:1] in {".", "،", "؛", ":"}
    ]
    assert bad == []


def test_full_stop_is_the_last_code_point(source: Source) -> None:
    for number in ("1", "6", "517"):
        assert text_ar(source, number).endswith(".")


def test_lam_alef_and_numbers(source: Source) -> None:
    assert "أعلاه" in text_ar(source, "1")
    assert "هالعأ" not in text_ar(source, "1")
    notes = " ".join(source.articles["4"].notes_ar)
    assert "19.12" in notes
    assert "21.91" not in notes


def test_lines_of_a_paragraph_are_top_to_bottom(source: Source) -> None:
    text = text_ar(source, "39")  # spans pages 21-22
    assert text.startswith("تعتبر بمثابة أخطاء جسيمة")
    assert text.endswith("وتحرير محضر بشأنها.")
    assert source.source_pages(Language.AR, source.articles["39"].pages_ar) == (21, 22)


def test_small_type_article_heading_is_found(source: Source) -> None:
    assert text_ar(source, "517").startswith("يجب أن يكون عقد الشغل الخاص بالأجانب")
    assert source.source_pages(Language.AR, source.articles["517"].pages_ar) == (140, 140)


def test_hierarchy_fields_are_lists_of_headings(source: Source) -> None:
    a = source.articles["39"]
    assert a.hierarchy_path_ar == [
        "الكتاب الأول: الاتفاقيات المتعلقة بالشغل",
        "القسم الأول: عقد الشغل",
        "الباب الخامس: توقف عقد الشغل وإنهاؤه",
        "الفرع الثاني: كيفيات إنهاء عقد الشغل",
    ]
    assert len(a.hierarchy_path_fr) == 4
    assert a.hierarchy_path_fr[2].startswith("Chapitre V")


def test_french_text(source: Source) -> None:
    fr = source.articles["39"].text_fr
    assert fr is not None
    assert fr.startswith("Sont considérées comme fautes graves")
    assert "10. le refus délibéré" in fr


def test_search_text_is_folded_and_text_untouched(source: Source) -> None:
    a = source.articles["1"]
    assert "أحكام" in (a.text_ar or "")
    assert "احكام" in (a.search_text_ar or "")
    assert "أ" not in (a.search_text_ar or "")


def test_version_mismatch_on_test_articles(source: Source) -> None:
    articles = source.articles
    assert articles["4"].fr_version_mismatch is True
    assert articles["256"].fr_version_mismatch is True
    assert articles["256"].text_fr == ""
    assert any("status differs" in r for r in articles["256"].fr_mismatch_reasons)
    assert articles["1"].fr_version_mismatch is False
    assert articles["39"].fr_version_mismatch is False


def test_no_ocr_needed(source: Source) -> None:
    assert not any(p.ocr for pages in source.ingest.pages.values() for p in pages)


# --- whole-document checks (full PDFs only) ---------------------------------------------


def test_all_articles_in_both_languages(full: Source) -> None:
    articles = full.articles
    assert list(articles) == [str(n) for n in range(1, 590)]
    assert all(a.text_ar for a in articles.values())


def test_flagged_articles(full: Source) -> None:
    flagged = {n for n, a in full.articles.items() if a.fr_version_mismatch}
    assert {"4", "32", "193", "256"} <= flagged
    assert full.articles["575"].fr_version_mismatch is False  # amended in 2011, in the FR text
