from __future__ import annotations

from datetime import date

import pytest

from morocco_legal_rag.chunking.build import (
    article_label,
    build_chunks,
    chunk_id,
    histogram_label,
)
from morocco_legal_rag.schemas import Article, Language, LawStatus, ManifestEntry

pytestmark = pytest.mark.unit

LAW = "code-du-travail"


def entry(language: Language, version_date: date) -> ManifestEntry:
    return ManifestEntry(
        law_id=LAW,
        title_fr="Code du travail",
        title_ar="مدونة الشغل",
        law_number="65.99",
        language=language,
        file=f"{LAW}/{language}.pdf",
        source_url="https://adala.justice.gov.ma/x.pdf",
        downloaded_at=date(2026, 11, 1),
        publication_date="TODO:verify",
        bo_number="TODO:verify",
        status=LawStatus.IN_FORCE if language is Language.AR else LawStatus.AMENDED,
        consolidated=True,
        version_date=version_date,
        sha256="0" * 64,
    )


ENTRIES = [entry(Language.AR, date(2026, 7, 16)), entry(Language.FR, date(2011, 10, 26))]


def article(
    number: str,
    ar: str | None,
    fr: str | None,
    *,
    reasons: list[str] | None = None,
    pages_ar: list[int] | None = None,
    pages_fr: list[int] | None = None,
) -> Article:
    def pages(text: str | None, given: list[int] | None) -> list[int]:
        return given or ([10] * len(text.split("\n")) if text else [])

    p_ar, p_fr = pages(ar, pages_ar), pages(fr, pages_fr)
    return Article(
        law_id=LAW,
        article_number=number,
        text_ar=ar,
        text_fr=fr,
        search_text_ar=ar,
        search_text_fr=fr,
        hierarchy_path_ar=["الكتاب الأول", "القسم الأول"],
        hierarchy_path_fr=["Livre I", "Titre premier"],
        pages_ar=(p_ar[0], p_ar[-1] + 1) if p_ar else None,
        pages_fr=(p_fr[0], p_fr[-1] + 1) if p_fr else None,
        paragraph_pages_ar=p_ar,
        paragraph_pages_fr=p_fr,
        fr_version_mismatch=bool(reasons),
        fr_mismatch_reasons=reasons or [],
    )


def by_id(articles: list[Article], budget: int = 250):
    chunks, report = build_chunks(articles, ENTRIES, budget=budget)
    return {c.chunk_id: c for c in chunks}, report


def test_chunk_id_format() -> None:
    assert chunk_id(LAW, Language.AR, "39", 1) == "code-du-travail:ar:art-39:p01"
    assert chunk_id(LAW, Language.FR, "16-bis", 12) == "code-du-travail:fr:art-16-bis:p12"


def test_article_labels_in_each_language() -> None:
    assert article_label("39", Language.AR) == "المادة 39"
    assert article_label("39", Language.FR) == "Article 39"
    assert article_label("16-bis", Language.AR) == "المادة 16 مكررة"
    assert article_label("16-bis", Language.FR) == "Article 16 bis"
    assert article_label("2-12", Language.FR) == "Article 2-12"
    assert article_label("2-12-bis", Language.AR) == "المادة 2-12 مكررة"


@pytest.mark.parametrize(
    ("words", "label"), [(0, "0-50"), (50, "0-50"), (51, "51-100"), (250, "201-250"), (251, ">250")]
)
def test_histogram_labels(words: int, label: str) -> None:
    assert histogram_label(words) == label


def test_short_article_gives_one_linked_chunk_per_language() -> None:
    chunks, _ = by_id([article("39", "نص المادة.", "Texte de l'article.")])
    ar, fr = chunks[f"{LAW}:ar:art-39:p01"], chunks[f"{LAW}:fr:art-39:p01"]
    assert ar.text == "نص المادة."
    assert ar.counterpart_ids == [fr.chunk_id]
    assert ar.aligned_counterpart_id == fr.chunk_id
    assert fr.aligned_counterpart_id == ar.chunk_id
    assert (ar.part, ar.part_count) == (1, 1)
    assert ar.metadata.hierarchy_path_fr == ["Livre I", "Titre premier"]


def test_embed_text_header_names_law_headings_and_article() -> None:
    chunks, _ = by_id([article("39", "نص المادة.", "Texte de l'article.")])
    ar, fr = chunks[f"{LAW}:ar:art-39:p01"], chunks[f"{LAW}:fr:art-39:p01"]
    assert ar.embed_text == "مدونة الشغل\nالكتاب الأول > القسم الأول\nالمادة 39\n\nنص المادة."
    assert fr.embed_text == (
        "Code du travail\nLivre I > Titre premier\nArticle 39\n\nTexte de l'article."
    )
    assert fr.embed_text.endswith(fr.text)


def test_stale_french_chunk_is_marked_in_header_and_metadata() -> None:
    chunks, report = by_id([article("32", "نص معدل.", "Texte ancien.", reasons=["amended"])])
    ar, fr = chunks[f"{LAW}:ar:art-32:p01"], chunks[f"{LAW}:fr:art-32:p01"]
    assert "Article 32 [version 2011, may be outdated]" in fr.embed_text
    assert fr.text == "Texte ancien."
    assert "outdated" not in ar.embed_text
    assert ar.metadata.fr_version_mismatch
    assert fr.metadata.fr_version_mismatch
    assert report.fr_version_mismatch == ["32"]


def test_empty_french_article_gives_no_french_chunk() -> None:
    chunks, report = by_id([article("256", "نص.", "", reasons=["status differs"])])
    assert list(chunks) == [f"{LAW}:ar:art-256:p01"]
    assert chunks[f"{LAW}:ar:art-256:p01"].counterpart_ids == []
    assert report.empty == {"fr": ["256"]}
    assert report.chunks == {"ar": 1, "fr": 0}


def test_long_article_is_split_at_the_same_paragraphs_in_both_languages() -> None:
    ar = "\n".join(["مقدمة:", "- أ ب ج د", "- هـ و ز ح", "- ط ي ك ل"])
    fr = "\n".join(["Introduction :", "- a b c d", "- e f g h", "- i j k l"])
    chunks, report = by_id(
        [article("39", ar, fr, pages_ar=[21, 21, 22, 22], pages_fr=[30, 30, 30, 31])], budget=11
    )
    assert report.split_articles == {"ar": ["39"], "fr": ["39"]}
    ar2, fr2 = chunks[f"{LAW}:ar:art-39:p02"], chunks[f"{LAW}:fr:art-39:p02"]
    assert ar2.aligned_counterpart_id == fr2.chunk_id
    assert (ar2.paragraph_start, ar2.paragraph_end) == (fr2.paragraph_start, fr2.paragraph_end)
    assert ar2.lead_in == "مقدمة:"
    assert "المادة 39 (الجزء 2/2)\nمقدمة: …\n\n" in ar2.embed_text
    assert "Article 39 (partie 2/2)\nIntroduction : …\n\n" in fr2.embed_text
    assert ar2.text.startswith("- ")
    assert (ar2.metadata.page_start, ar2.metadata.page_end) == (22, 23)
    first = chunks[f"{LAW}:ar:art-39:p01"]
    assert (first.metadata.page_start, first.metadata.page_end) == (21, 22)


def test_articles_with_different_paragraph_counts_are_split_independently() -> None:
    ar = "أ ب ج د هـ و ز ح ط ي"
    fr = "a b c d e.\nf g h i j."
    chunks, report = by_id([article("533", ar, fr)], budget=6)
    assert report.paragraph_count_differs == ["533"]
    assert report.independently_split == ["533"]
    fr1 = chunks[f"{LAW}:fr:art-533:p01"]
    assert fr1.aligned_counterpart_id is None
    assert len(fr1.counterpart_ids) == 2  # the Arabic, cut by words


def test_report_counts_and_histogram() -> None:
    _, report = by_id([article("1", "أ ب", "a b c"), article("2", "ج", "d")])
    assert report.articles == 2
    assert report.chunks == {"ar": 2, "fr": 2}
    assert report.word_histogram["fr"]["0-50"] == 2
    assert report.max_words == {"ar": 2, "fr": 3}


def test_articles_of_another_law_are_rejected() -> None:
    other = article("1", "أ", "a").model_copy(update={"law_id": "dahir-x"})
    with pytest.raises(ValueError, match="one law"):
        build_chunks([other], ENTRIES)


def test_text_without_a_manifest_entry_is_rejected() -> None:
    with pytest.raises(ValueError, match="no manifest entry"):
        build_chunks([article("1", "أ", "a")], ENTRIES[:1])


def test_token_cap_resplits_only_articles_over_the_cap() -> None:
    long_ar = "\n".join(["كلمة " * 20] * 4).strip()
    long_fr = "\n".join(["mot " * 20] * 4).strip()

    def count(text: str) -> int:  # pretend every character is a token
        return len(text)

    articles = [article("1", "أ ب", "a b"), article("2", long_ar, long_fr)]
    chunks, report = build_chunks(articles, ENTRIES, token_counter=count, token_cap=300)
    assert report.resplit_for_tokens == ["2"]
    assert report.token_cap == 300
    assert all(count(c.embed_text) <= 300 for c in chunks)
    two = [c for c in chunks if c.metadata.article_number == "2"]
    assert len(two) > 2
    assert {c.chunk_id for c in chunks if c.metadata.article_number == "1"} == {
        f"{LAW}:ar:art-1:p01",
        f"{LAW}:fr:art-1:p01",
    }
    assert sum(report.token_histogram["ar"].values()) == report.chunks["ar"]
    assert report.max_tokens["fr"] <= 300


def test_without_token_counter_the_report_has_no_token_fields() -> None:
    _, report = build_chunks([article("1", "أ", "a")], ENTRIES)
    assert report.token_cap is None
    assert report.token_histogram == {}
