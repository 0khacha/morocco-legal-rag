from __future__ import annotations

from typing import Any

import pytest

from morocco_legal_rag.evaluation.harness import (
    PROVISIONAL,
    EvalReport,
    EvalRow,
    article_of,
    candidate_recall,
    distinct_articles,
    first_rank,
    key_fact_covered,
    metrics,
    refused_at,
    render,
    threshold_sweep,
)
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit

LAW = "code-du-travail"


def row(**overrides: Any) -> EvalRow:
    data: dict[str, Any] = {
        "id": "g001",
        "language": "fr",
        "type": "single",
        "status": "draft",
        "question": "q",
        "expected": ["184"],
        "articles": {s: ["184", "185"] for s in ("bm25", "dense", "fused", "final")},
        "ranks": {s: 1 for s in ("bm25", "dense", "fused", "final")},
        "top_score": 0.9,
        "looked_up": False,
        "is_darija": False,
        "rewritten": False,
        "fused_candidates": [],
        "candidate_scores": {},
        "chunk_articles": {},
        "cited": ["184"],
        "key_facts_covered": 1,
        "key_facts_total": 2,
    }
    return EvalRow(**{**data, **overrides})


def test_article_helpers() -> None:
    ids = [f"{LAW}:ar:art-39:p01", f"{LAW}:fr:art-39:p01", f"{LAW}:ar:art-40:p02"]
    assert article_of(ids[2]) == f"{LAW}:40"
    assert distinct_articles(ids) == [f"{LAW}:39", f"{LAW}:40"]
    assert first_rank(["12", "39", "40"], ["40", "39"]) == 2
    assert first_rank(["12"], ["39"]) is None


def test_metrics_split_answerable_and_no_answer() -> None:
    rows = [
        row(),
        row(id="g002", ranks={"bm25": None, "dense": 3, "fused": 2, "final": 2}, cited=["185"]),
        row(
            id="g003",
            ranks=dict.fromkeys(("bm25", "dense", "fused", "final")),
            refused=True,
            refusal_kind="not_found",
            cited=[],
        ),
        row(id="g004", type="no_answer", expected=[], refused=True, refusal_kind="not_found"),
        row(id="g005", type="no_answer", expected=[], refused=False, cited=["9"]),
    ]
    m = metrics(rows)
    assert m["answerable"] == 3 and m["no_answer"] == 2
    assert m["recall@5_final"] == pytest.approx(2 / 3)
    assert m["recall@5_bm25"] == pytest.approx(1 / 3)
    assert m["mrr"] == pytest.approx((1 + 0.5 + 0) / 3)
    assert m["correct_refusal_rate"] == 0.5
    assert m["false_refusal_rate"] == pytest.approx(1 / 3)
    assert m["citation_accuracy"] == 0.5  # g001 cites 184 (expected), g002 cites 185
    assert m["key_fact_coverage"] == 0.5


def test_full_recall_needs_every_expected_article() -> None:
    multi = row(
        type="multi_article",
        expected=["231", "232"],
        articles={s: ["231", "9", "232"] for s in ("bm25", "dense", "fused", "final")},
    )
    partial = row(
        type="multi_article",
        expected=["231", "240"],
        articles={s: ["231", "9"] for s in ("bm25", "dense", "fused", "final")},
    )
    assert metrics([multi, partial])["full_recall@5_multi"] == 0.5


def test_threshold_sweep_lets_named_articles_through() -> None:
    rows = [
        row(top_score=0.9),
        row(id="g002", top_score=None, looked_up=True),
        row(id="g003", top_score=0.1, language="darija"),
        row(id="g004", type="no_answer", expected=[], top_score=0.004),
    ]
    sweep = {s["threshold"]: s for s in threshold_sweep(rows, [0.0, 0.2])}
    assert sweep[0.0]["correct_refusal_rate"] == 0.0
    assert sweep[0.2]["correct_refusal_rate"] == 1.0
    assert sweep[0.2]["false_refusal_rate"] == pytest.approx(1 / 3)  # only the Darija one
    assert sweep[0.2]["false_refusal_rate_non_darija"] == 0.0
    assert sweep[0.2]["darija_refused"] == 1.0


def test_threshold_sweep_counts_generation_refusals_past_the_gate() -> None:
    rows = [
        row(top_score=0.9, generation_refused=True),  # passes every gate, then fails citations
        row(id="g002", top_score=0.05, generation_refused=False),
        row(id="g003", language="ar", top_score=0.05, generation_refused=True),
        row(id="g004", language="ar", type="no_answer", expected=[], top_score=0.01),
        row(id="g005", type="no_answer", expected=[], top_score=0.3, generation_refused=True),
    ]
    assert refused_at(rows[0], 0.0) and not refused_at(rows[1], 0.0)
    assert refused_at(rows[1], 0.1) and not refused_at(rows[1], 0.05)
    sweep = {s["threshold"]: s for s in threshold_sweep(rows, [0.0, 0.1])}
    assert sweep[0.0]["false_refusal_rate"] == pytest.approx(2 / 3)
    assert sweep[0.0]["correct_refusal_rate"] == 0.5
    assert sweep[0.1]["by_language"] == {
        "ar": {"correct_refusal_rate": 1.0, "false_refusal_rate": 1.0},
        "fr": {"correct_refusal_rate": 1.0, "false_refusal_rate": 1.0},
    }
    assert sweep[0.0]["by_language"]["ar"]["correct_refusal_rate"] == 0.0


def test_candidate_recall_reranks_only_the_first_n_candidates() -> None:
    cands = [f"{LAW}:fr:art-{n}:p01" for n in ("1", "2", "3", "4", "5", "184")]
    scores = dict(zip(cands, [0.5, 0.4, 0.3, 0.2, 0.1, 0.9], strict=True))
    r = row(fused_candidates=cands, candidate_scores=scores, expected=[f"{LAW}:184"])
    lookup = row(id="g002", looked_up=True)
    assert candidate_recall([r, lookup], 5) == 0.5  # 184 is the 6th candidate
    assert candidate_recall([r, lookup], 6) == 1.0


def test_key_fact_coverage_is_lexical() -> None:
    quote = "la durée normale de travail des salariés est fixée à 44 heures par semaine."
    assert key_fact_covered("44 heures par semaine", quote, Language.FR)
    assert not key_fact_covered("2288 heures par année", quote, Language.FR)
    assert key_fact_covered(
        "مدة الشغل 44 ساعة", "مدة الشغل العادية 44 ساعة في الأسبوع", Language.AR
    )


def report(provisional: bool) -> EvalReport:
    return EvalReport(
        created_at="2026-12-03T00:00:00+00:00",
        provisional=provisional,
        golden_total=100,
        golden_reviewed=0 if provisional else 100,
        golden_draft=100 if provisional else 0,
        used=2,
        include_drafts=provisional,
        include_unreviewed_lexicon=False,
        lexicon="0 of 46 entries reviewed",
        settings={
            "embedder": "e",
            "reranker": "r",
            "rerank_candidates": 15,
            "rerank_max_tokens": 256,
            "top_k": 5,
            "refusal_threshold": 0.2,
            "torch_threads": 8,
        },
        rows=[
            row(),
            row(id="g002", type="no_answer", expected=[], refused=True, refusal_kind="not_found"),
        ],
    )


def test_provisional_report_is_labelled_at_the_top() -> None:
    text = render(report(provisional=True))
    first = text.splitlines()[0]
    assert PROVISIONAL in first
    assert "0 of 100 golden entries reviewed (100 draft)" in first
    assert "| Hybrid + rerank | 100% |" in text
    assert "## By language" in text and "## By type" in text
    assert "| g002 | fr | no_answer | - |" in text


def test_reviewed_report_has_no_provisional_label() -> None:
    text = render(report(provisional=False))
    assert PROVISIONAL not in text
    assert "2 used (human-reviewed only;" in text


def test_ai_reviewed_report_is_not_provisional_and_says_what_it_used() -> None:
    from dataclasses import replace

    ai = replace(
        report(provisional=False),
        min_status="ai-reviewed",
        golden_reviewed=0,
        golden_ai_reviewed=100,
    )
    text = render(ai)
    assert PROVISIONAL not in text
    assert "Golden set: 0 reviewed, 100 AI-reviewed, 0 other;" in text
    assert "(AI-reviewed and human-reviewed;" in text


def test_false_refusal_causes_and_worst_list() -> None:
    from morocco_legal_rag.evaluation.harness import false_refusal_cause, false_refusals

    none = dict.fromkeys(("bm25", "dense", "fused", "final"))
    cands = [f"{LAW}:ar:art-9:p01", f"{LAW}:ar:art-184:p01"]
    rows = [
        row(id="d", language="darija", refused=True, refusal_kind="rephrase"),
        row(
            id="w",
            ranks=none,
            refused=True,
            refusal_kind="not_found",
            fused_candidates=cands[:1],
            candidate_scores={cands[0]: 0.1},
            chunk_articles={cands[0]: "9"},
        ),
        row(
            id="l",
            refused=True,
            refusal_kind="not_found",
            fused_candidates=cands,
            candidate_scores={cands[0]: 0.15, cands[1]: 0.05},
            chunk_articles={cands[0]: "9", cands[1]: "184"},
        ),
        row(id="g", refused=True, refusal_kind="uncited"),
        row(id="ok"),
    ]
    assert [false_refusal_cause(r) for r in rows[:4]] == [
        "darija",
        "wrong_article",
        "low_score_correct",
        "generation",
    ]
    data = false_refusals(rows)
    assert data["count"] == 4
    assert data["by_cause"] == {
        "darija": 1,
        "generation": 1,
        "low_score_correct": 1,
        "wrong_article": 1,
    }
    worst = data["worst"]
    assert isinstance(worst, list)
    assert [w["id"] for w in worst][:2] == ["d", "g"] or worst[0]["expected_score"] is None
    low = next(w for w in worst if w["id"] == "l")
    assert low["expected_score"] == 0.05
    assert [t["article"] for t in low["top3"]] == ["9", "184"]


def test_scope_check_in_the_sweep_and_the_causes() -> None:
    from morocco_legal_rag.evaluation.harness import false_refusal_cause

    blocked = row(
        id="g010",
        top_score=0.3,
        refused=True,
        refusal_kind="out_of_scope",
        scope_domain="fiscalite",
        scope_blocks=True,
        scope_refused=True,
        generation_refused=False,
    )
    gated = row(
        id="g011",
        top_score=0.01,
        refused=True,
        refusal_kind="out_of_scope",
        scope_domain="fiscalite",
        generation_refused=False,
    )
    assert refused_at(blocked, 0.0) and refused_at(blocked, 0.2)  # any threshold
    assert refused_at(gated, 0.05) and not refused_at(gated, 0.005)
    assert false_refusal_cause(blocked) == "out_of_scope"
    assert false_refusal_cause(gated) == "low_score_correct"  # the gate refused it anyway


def test_cited_articles_are_law_qualified_like_the_expected_ones() -> None:
    from test_generate import HOURS_AR, HOURS_FR, StubRetriever, chunk

    from morocco_legal_rag.config import Settings
    from morocco_legal_rag.evaluation.golden import GoldenEntry
    from morocco_legal_rag.evaluation.harness import make_row
    from morocco_legal_rag.generate.answer import Answerer
    from morocco_legal_rag.generate.llm import MockLLM

    retriever = StubRetriever(
        [chunk(Language.FR, HOURS_FR), chunk(Language.AR, HOURS_AR)], score=0.9
    )
    answer = Answerer(Settings(), retriever, MockLLM()).ask("Quelle est la durée du travail ?")  # type: ignore[arg-type]
    entry = GoldenEntry(
        id="g001",
        question="Quelle est la durée du travail ?",
        language="fr",
        expected_articles=[f"{LAW}:184"],
        key_facts=["44 heures"],
        type="single",
    )
    row = make_row(entry, answer.retrieval, answer)  # type: ignore[arg-type]
    assert row.cited == [f"{LAW}:184"]
    assert metrics([row])["citation_accuracy"] == 1.0


def test_rows_are_grouped_by_the_law_of_their_expected_articles() -> None:
    from morocco_legal_rag.evaluation.harness import grouped, law_of

    rows = [
        row(expected=[f"{LAW}:184"]),
        row(
            id="g002",
            expected=["loi-09-08:7"],
            ranks=dict.fromkeys(("bm25", "dense", "fused", "final")),
        ),
        row(id="g003", type="no_answer", expected=[]),
    ]
    assert [law_of(r) for r in rows] == ["code-du-travail", "loi-09-08", "none"]
    by_law = grouped(rows, law_of)
    assert by_law["code-du-travail"]["recall@5_final"] == 1.0
    assert by_law["loi-09-08"]["recall@5_final"] == 0.0


def test_citation_breakdown() -> None:
    from morocco_legal_rag.evaluation.harness import citation_breakdown

    rows = [
        row(cited=["184"]),  # expected
        row(id="g002", cited=["185"]),  # expected 184 is at rank 1 of final: lower in top 5
        row(
            id="g003",
            cited=["9"],
            ranks=dict.fromkeys(("bm25", "dense", "fused", "final")),
        ),  # expected not in the top 5
        row(id="g004", type="no_answer", expected=[], cited=["9"]),  # not counted
    ]
    assert citation_breakdown(rows) == {
        "cited": 3,
        "expected": 1,
        "expected_lower_in_top5": 1,
        "expected_not_in_top5": 1,
    }


def test_a_saved_row_takes_the_current_labels() -> None:
    from morocco_legal_rag.evaluation.golden import GoldenEntry
    from morocco_legal_rag.evaluation.harness import relabel

    saved = row(
        expected=[f"{LAW}:277"],
        articles={s: [f"{LAW}:281", f"{LAW}:277"] for s in ("bm25", "dense", "fused", "final")},
        ranks={s: 2 for s in ("bm25", "dense", "fused", "final")},
    )
    entry = GoldenEntry(
        id="g001",
        question="Puis-je tout léguer ?",
        language="fr",
        expected_articles=[f"{LAW}:277", f"{LAW}:281"],
        key_facts=["le tiers"],
        type="multi_article",
    )
    fresh = relabel(saved, entry)
    assert fresh.expected == [f"{LAW}:277", f"{LAW}:281"] and fresh.type == "multi_article"
    assert fresh.ranks["final"] == 1  # 281, now expected, is ranked first


def test_three_way_outcome_of_answerable_questions() -> None:
    rows = [
        row(id="g1"),  # cites an expected article
        row(id="g2", cited=["185"]),  # answers from another article
        row(id="g3", cited=["185", "184"]),  # one expected article among the cited is enough
        row(id="g4", refused=True, refusal_kind="not_found", cited=[]),
        row(id="g5", type="no_answer", expected=[], cited=["185"]),  # not answerable: left out
    ]
    assert [r.outcome for r in rows[:4]] == ["correct", "wrong", "correct", "refused"]
    m = metrics(rows)
    assert (m["answers_correct"], m["answers_wrong"], m["answers_refused"]) == (2, 1, 1)
    assert m["wrong_answer_rate"] == 0.25
