"""The real BGE-M3 embedder and bge-reranker-v2-m3 (marked slow: not run by default or in CI).

Run with ``uv sync --extra ml`` and ``uv run pytest -m slow``. The models are downloaded
once at the revisions pinned in config.py.
"""

from __future__ import annotations

import importlib.util

import pytest

from morocco_legal_rag.article_ref import chunk_article_key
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


def _real_reranker(settings: Settings):  # type: ignore[no-untyped-def]
    """The reranker of ``settings.reranker_backend``, as the CLI loads it."""
    from morocco_legal_rag.cli import _reranker

    if settings.reranker_backend == "onnx-int8" and importlib.util.find_spec("onnx") is None:
        pytest.skip("the onnx extra is not installed (uv sync --extra ml --extra onnx)")
    return _reranker(settings, fake=False)


@pytest.mark.parametrize("backend", ["onnx-int8", "fp32"])
def test_reranker_prefers_the_answer_and_scores_in_unit_range(backend: str) -> None:
    reranker = _real_reranker(Settings(reranker_backend=backend))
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
    from morocco_legal_rag.index.models import BgeM3Embedder
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.search import Retriever

    settings = Settings()  # the default reranker backend (int8 ONNX)
    reranker = _real_reranker(settings)
    embedder = BgeM3Embedder(
        settings.embedding_model, settings.embedding_revision, max_tokens=settings.token_cap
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
    found = [chunk_article_key(h.chunk.chunk_id) for h in result.hits[:5]]
    assert set(query.expected) & set(found), found
    assert result.top_score is not None
    assert result.top_score >= Settings().refusal_threshold


def test_int8_scores_do_not_depend_on_the_other_pairs() -> None:
    # Dynamic quantization scales activations per batch: batched, a pair's score moved with
    # its batch-mates (0.867 alone, 0.862 / 0.894 in batches of 8). Pairs are scored alone.
    reranker = _real_reranker(Settings(reranker_backend="onnx-int8"))
    query = "Quelle est la durée normale du travail par semaine ?"
    alone = reranker.score(query, [HOURS_FR])[0]
    with_others = reranker.score(query, [MATERNITY_FR, HOURS_FR, HOURS_AR])[1]
    assert alone == with_others


# --- scope switch-off once the Code de la famille is indexed (slow, real index) -------------

FAMILY_QUESTIONS = [
    ("Quelles sont les conditions du divorce par consentement mutuel ?", True),
    ("من له الحق في حضانة الأطفال بعد الطلاق؟", True),
    ("هل يجب على الأب نفقة أولاده بعد الطلاق؟", False),
    ("Mon mari ne paie pas la pension alimentaire des enfants. Que prévoit la loi ?", False),
]
TRAPS = [
    "Je suis enseignante dans un lycée public. Combien de semaines de congé de maternité ?",
    "Quel est le taux de cotisation CNSS payé par l'employeur sur mon salaire ?",
]


@pytest.fixture(scope="module")
def answerer(real_retriever):  # type: ignore[no-untyped-def]
    from morocco_legal_rag.generate.answer import Answerer
    from morocco_legal_rag.generate.llm import MockLLM

    answerer = Answerer(Settings(), real_retriever, MockLLM())
    if "code-de-la-famille" not in answerer.laws:
        pytest.skip("the Code de la famille is not indexed")
    return answerer


@pytest.mark.parametrize(("question", "lawyer_line"), FAMILY_QUESTIONS)
def test_family_questions_are_answered_from_the_code_de_la_famille(
    answerer,
    question: str,
    lawyer_line: bool,  # type: ignore[no-untyped-def]
) -> None:
    assert "famille" not in {d.id for d in answerer.scope.domains}
    answer = answerer.ask(question)
    assert not answer.refused, answer.refusal_kind
    cited = {
        answerer.retriever.chunks[s.chunk_id].metadata.law_id
        for s in answer.sources
        if s.printed_quote
    }
    assert cited == {"code-de-la-famille"}
    assert (answer.personal_note is not None) is lawyer_line  # divorce and custody only


@pytest.mark.parametrize("question", TRAPS)
def test_public_sector_and_cnss_traps_are_still_out_of_scope(answerer, question: str) -> None:  # type: ignore[no-untyped-def]
    answer = answerer.ask(question)
    assert answer.refused and answer.refusal_kind == "out_of_scope"
