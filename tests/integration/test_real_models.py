"""The real BGE-M3 embedder and bge-reranker-v2-m3 (marked slow: not run by default or in CI).

Run with ``uv sync --extra ml`` and ``uv run pytest -m slow``. The models are downloaded
once at the revisions pinned in config.py.
"""

from __future__ import annotations

import importlib.util

import pytest

from morocco_legal_rag.config import Settings

pytestmark = [
    pytest.mark.slow,
    pytest.mark.integration,
    pytest.mark.skipif(
        importlib.util.find_spec("sentence_transformers") is None,
        reason="the ml extra is not installed (uv sync --extra ml)",
    ),
]

HOURS_AR = "تحدد مدة الشغل العادية في 44 ساعة في الأسبوع."
HOURS_FR = "La durée normale de travail est fixée à 44 heures par semaine."
MATERNITY_FR = "La salariée dispose d'un congé de maternité de quatorze semaines."


def _embedder():  # type: ignore[no-untyped-def]
    from morocco_legal_rag.index.models import BgeM3Embedder

    settings = Settings()
    return BgeM3Embedder(
        settings.embedding_model, settings.embedding_revision, max_tokens=settings.token_cap
    )


def test_bge_m3_matches_across_arabic_and_french() -> None:
    embedder = _embedder()
    assert embedder.dim == 1024
    hours_ar, hours_fr, maternity = embedder.encode([HOURS_AR, HOURS_FR, MATERNITY_FR])
    assert float(hours_ar @ hours_fr) > float(hours_ar @ maternity)


@pytest.mark.xfail(
    strict=True,
    reason="known gap: BGE-M3 does not map Darija vocabulary (السوايع, الخدمة, السيمانة) to "
    "MSA (ساعة, الشغل, الأسبوع); fixed by Darija query rewriting, not by the embedder",
)
def test_bge_m3_matches_darija_to_msa() -> None:
    darija, hours_ar, maternity = _embedder().encode(
        ["شحال ديال السوايع ديال الخدمة فالسيمانة؟", HOURS_AR, MATERNITY_FR]
    )
    assert float(darija @ hours_ar) > float(darija @ maternity)


def test_reranker_prefers_the_answer_and_scores_in_unit_range() -> None:
    from morocco_legal_rag.index.models import BgeReranker

    settings = Settings()
    reranker = BgeReranker(settings.reranker_model, settings.reranker_revision)
    relevant, other = reranker.score(
        "Quelle est la durée normale du travail par semaine ?", [HOURS_FR, MATERNITY_FR]
    )
    assert 0.0 <= other < relevant <= 1.0


def _darija_smoke_cases() -> list[object]:
    """The smoke set's Darija queries; strict xfail until every lexicon term they use is reviewed.

    Once the lexicon entries a query relies on are reviewed, the rewritten query reaches the
    expected article and the case runs as a normal test (no edit needed here).
    """
    from pathlib import Path

    from morocco_legal_rag.lang.darija import Lexicon, analyze
    from morocco_legal_rag.retrieve.smoke import load_smoke_set

    repo = Path(__file__).resolve().parents[2]
    lexicon = Lexicon.load(repo / "data" / "lexicons" / "darija_msa.yaml")
    status = {e.darija: e.status for e in lexicon.entries}
    cases: list[object] = []
    for query in load_smoke_set(repo / "data" / "eval" / "smoke.yaml"):
        if query.kind != "darija":
            continue
        terms = analyze(query.query, lexicon).terms
        unreviewed = [t for t in terms if status[t] != "reviewed"]
        marks = (
            [
                pytest.mark.xfail(
                    strict=True,
                    reason=f"lexicon terms not reviewed yet: {', '.join(unreviewed)}",
                )
            ]
            if unreviewed
            else []
        )
        cases.append(pytest.param(query, id=query.id, marks=marks))
    return cases


@pytest.fixture(scope="module")
def real_retriever():  # type: ignore[no-untyped-def]
    from morocco_legal_rag.index.models import BgeM3Embedder, BgeReranker
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.search import Retriever

    settings = Settings()
    embedder = BgeM3Embedder(
        settings.embedding_model, settings.embedding_revision, max_tokens=settings.token_cap
    )
    reranker = BgeReranker(
        settings.reranker_model,
        settings.reranker_revision,
        max_tokens=settings.rerank_max_tokens,
    )
    try:
        retriever = Retriever.open(settings, embedder, reranker)
    except IndexUnavailableError as error:
        pytest.skip(f"no real index: {error}")
    yield retriever
    retriever.close()


@pytest.mark.parametrize("query", _darija_smoke_cases())
def test_darija_smoke_query_finds_the_article(real_retriever, query) -> None:  # type: ignore[no-untyped-def]
    result = real_retriever.search(query.query)
    found = [h.chunk.metadata.article_number for h in result.hits[:5]]
    assert set(query.expected) & set(found), found
    assert result.top_score is not None
    assert result.top_score >= Settings().refusal_threshold
