from __future__ import annotations

import pytest

from morocco_legal_rag.config import Settings
from morocco_legal_rag.lang.darija import DarijaAnalysis, Lexicon, LexiconEntry
from morocco_legal_rag.retrieve.rewrite import (
    MockRewriter,
    Rewrite,
    condense_question,
    make_rewriter,
    rewrite_query,
)
from morocco_legal_rag.retrieve.search import Candidates

pytestmark = pytest.mark.unit

RH = (
    "Je suis RH et je prépare les plannings : quel est le minimum de repos par semaine que je "
    "dois laisser à chaque employé ?"
)
SITUATION = (
    "Je travaille dans un restaurant depuis un an et mon patron vient de changer. "
    "Combien de jours de congé payé ai-je acquis depuis mon embauche ?"
)


def test_condense_keeps_the_question_after_the_colon() -> None:
    assert condense_question(RH) == (
        "quel est le minimum de repos par semaine que je dois laisser à chaque employé ?"
    )


def test_condense_keeps_the_last_question_sentence() -> None:
    assert condense_question(SITUATION) == (
        "Combien de jours de congé payé ai-je acquis depuis mon embauche ?"
    )


@pytest.mark.parametrize(
    "query",
    [
        "Combien de jours de congé payé ai-je ?",  # short already
        "Je travaille dans un restaurant depuis un an et mon patron vient de changer tout.",
        # the question alone has no content left: "Il a le droit ?"
        "Mon employeur veut me faire signer un CDD pour un poste qui existe toute l'année. "
        "Il a le droit ?",
    ],
)
def test_condense_leaves_short_vague_or_question_less_queries(query: str) -> None:
    assert condense_question(query) is None


def test_condensed_question_is_an_exact_slice() -> None:
    for query in (RH, SITUATION):
        condensed = condense_question(query)
        assert condensed is not None and condensed in query


def test_mock_rewriter_combines_darija_and_condensing() -> None:
    darija = DarijaAnalysis(is_darija=True, rewritten="كم ساعة في الأسبوع؟")
    assert MockRewriter().rewrite("شحال من ساعة فالسيمانة؟", darija) == Rewrite(
        "كم ساعة في الأسبوع؟", ("darija",)
    )
    plain = DarijaAnalysis(is_darija=False)
    assert MockRewriter().rewrite(RH, plain) == Rewrite(condense_question(RH) or "", ("condensed",))
    assert MockRewriter(condense=False).rewrite(RH, plain) is None
    assert MockRewriter().rewrite("Quelle est la durée du travail ?", plain) is None


def test_rewrite_query_uses_reviewed_lexicon_terms() -> None:
    lexicon = Lexicon(
        entries=[LexiconEntry(darija="السيمانة", msa="الأسبوع", fr="semaine", status="reviewed")]
    )
    darija, rewrite = rewrite_query("شحال من ساعة فالسيمانة؟", lexicon, MockRewriter())
    assert darija.is_darija
    assert rewrite is not None and "الأسبوع" in rewrite.text and rewrite.kinds == ("darija",)
    assert rewrite_query("شحال من ساعة فالسيمانة؟", lexicon, None)[1] is None


def test_make_rewriter() -> None:
    from morocco_legal_rag.retrieve.llm_rewrite import GeminiRewriter

    assert make_rewriter(Settings()).name == "mock(no-condense)"  # type: ignore[union-attr]
    assert make_rewriter(Settings(rewrite_condense=True)).name == "mock"  # type: ignore[union-attr]
    assert make_rewriter(Settings(query_rewriter="off")) is None
    gemini = make_rewriter(
        Settings(query_rewriter="gemini+lexicon", gemini_api_key="k", rewrite_cache=None)
    )
    assert isinstance(gemini, GeminiRewriter)
    assert gemini.name == "gemini:gemini-2.5-flash:v1+lexicon"
    # Former names (QUERY_REWRITER=gemini..., GEMINI_API_KEY) still build the same rewriter.
    with pytest.raises(ValueError, match="requires a rewriter model"):
        Settings(query_rewriter="gemini")
    # auto (the default): the LLM alone when one is configured, the lexicon without (CI).
    assert Settings().query_rewriter == "auto"
    assert Settings().active_rewriter == "mock"
    keyed = make_rewriter(Settings(gemini_api_key="k", rewrite_cache=None))
    assert isinstance(keyed, GeminiRewriter)
    assert keyed.name == "gemini:gemini-2.5-flash:v1"


def test_cached_candidates_from_before_rewriting_keep_their_darija_rewrite() -> None:
    old = {
        "query": "q",
        "script": "ar",
        "article_refs": [],
        "bm25_languages": ["ar"],
        "rankings": {},
        "fused": {},
        "darija": {"is_darija": True, "markers": [], "terms": [], "rewritten": "r"},
        "timings_ms": {},
    }
    found = Candidates.from_json(old)
    assert found.rewritten == "r" and found.rewrite_kinds == ["darija"]
    plain = Candidates.from_json({**old, "darija": {"is_darija": False}})
    assert plain.rewritten is None and plain.rewrite_kinds == []
