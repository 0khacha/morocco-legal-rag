"""The evaluation harness behind ``mlrag eval``.

For each golden question it runs retrieval once and generation (MockLLM) from that result,
and records article-level ranks for every retrieval stage (BM25, dense, RRF fusion, final
reranked hits), the rerank scores of every candidate, the refusal decision, the cited
articles and a lexical key-fact coverage.

Metrics (answerable = every type but ``no_answer``):

* Recall@5: an expected article is among the first 5 distinct articles retrieved.
* Full recall@5 (multi-article questions): every expected article is in the first 5.
* MRR: mean of 1 / rank of the first expected article (0 when absent).
* Correct refusal rate: no-answer questions refused. False refusal rate: answerable
  questions refused.
* Citation accuracy: cited articles (in answered, answerable questions) that are expected.
* Key-fact coverage: key facts whose content words are mostly (>= 60 %) in the printed
  quotes of the answer. A lexical proxy, not a faithfulness judge (that needs a real model,
  not implemented yet); with MockLLM, which quotes one sentence, it is a lower bound.

Only reviewed golden entries are used unless drafts are included; a run with drafts or with
the unreviewed Darija lexicon is provisional, and its report says so at the top.
"""

from __future__ import annotations

import hashlib
import json
import statistics
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from morocco_legal_rag.article_ref import chunk_article_key
from morocco_legal_rag.config import Settings
from morocco_legal_rag.evaluation.golden import GoldenEntry, GoldenSet, MinStatus
from morocco_legal_rag.generate.answer import Answer, Answerer
from morocco_legal_rag.generate.llm import LLMProvider, LLMStopError, MockLLM
from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.retrieve.cache import (
    CandidateCache,
    cache_key,
    candidates_key,
    manifest_digest,
)
from morocco_legal_rag.retrieve.search import Retriever, SearchResult
from morocco_legal_rag.retrieve.smoke import percentile
from morocco_legal_rag.schemas import Language

K = 5
KEY_FACT_SHARE = 0.6
THRESHOLDS = (0.0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5)
PROVISIONAL = "PROVISIONAL — unreviewed golden set"
# Darija in Arabic script and in Latin letters (Arabizi): grouped in refusal breakdowns.
DARIJA_LANGUAGES = frozenset({"darija", "arabizi"})
STAGES_COMPARED = (
    ("bm25", "BM25 only"),
    ("dense", "Dense only"),
    ("fused", "Hybrid (RRF)"),
    ("final", "Hybrid + rerank"),
)


@dataclass
class EvalRow:
    """One golden question's outcome."""

    id: str
    language: str
    type: str
    status: str
    question: str
    expected: list[str]
    articles: dict[str, list[str]]  # stage -> distinct articles in rank order
    ranks: dict[str, int | None]  # stage -> rank of the first expected article
    top_score: float | None
    looked_up: bool
    is_darija: bool
    rewritten: bool  # a rewrite (Darija or condensed) was searched alongside the question
    fused_candidates: list[str]  # chunk ids, fused order, excluding looked-up chunks
    candidate_scores: dict[str, float]
    chunk_articles: dict[str, str]  # chunk id -> article, for the candidates
    refused: bool = False
    refusal_kind: str | None = None
    attempts: int = 0
    cited: list[str] = field(default_factory=list)
    key_facts_covered: int = 0
    key_facts_total: int = 0
    timings_ms: dict[str, float] = field(default_factory=dict)
    # Whether generation refuses (failed citations, model refusal) when the score gate lets
    # the question through; None in rows saved before it was recorded.
    generation_refused: bool | None = None
    scope_domain: str | None = None  # out-of-scope domain matched (any strength)
    scope_blocks: bool = False  # strong match, no confident hit: refused at any threshold
    scope_refused: bool = False  # refused by the scope check although the score gate passed
    rewrite_kinds: list[str] = field(default_factory=list)
    # The accepted answer: {"language", "paragraphs": [{"text", "citations": [{"chunk_id",
    # "quote"}]}]} (printed quotes), for the judge; None when refused or in older rows.
    answer: dict[str, Any] | None = None

    @property
    def answerable(self) -> bool:
        """The question has an answer in the corpus."""
        return self.type != "no_answer"

    @property
    def outcome(self) -> str:
        """refused, correct (an expected article is cited) or wrong (none is)."""
        if self.refused:
            return "refused"
        return "correct" if any(a in self.expected for a in self.cited) else "wrong"

    def recall(self, stage: str = "final", k: int = K) -> bool:
        """An expected article is in the stage's first ``k`` articles."""
        rank = self.ranks.get(stage)
        return rank is not None and rank <= k

    def full_recall(self, k: int = K) -> bool:
        """Every expected article is in the first ``k`` final articles."""
        return set(self.expected) <= set(self.articles.get("final", [])[:k])


def article_of(chunk_id: str) -> str:
    """The law-qualified article ID of a chunk (``…:art-39:p01`` → ``code-du-travail:39``)."""
    return chunk_article_key(chunk_id)


def distinct_articles(chunk_ids: Iterable[str]) -> list[str]:
    """Article numbers in first-seen order."""
    return list(dict.fromkeys(article_of(c) for c in chunk_ids))


def first_rank(articles: list[str], expected: list[str]) -> int | None:
    """1-based rank of the first expected article, or None."""
    return next((i for i, a in enumerate(articles, start=1) if a in expected), None)


def _stage_articles(result: SearchResult) -> dict[str, list[str]]:
    rankings = result.rankings

    def merged(prefix: str) -> list[str]:
        best: dict[str, int] = {}
        for name, ids in rankings.items():
            if name.startswith(prefix):
                for rank, article in enumerate(distinct_articles(ids), start=1):
                    best[article] = min(rank, best.get(article, rank))
        return sorted(best, key=lambda a: (best[a], a))

    return {
        "bm25": merged("bm25"),
        "dense": merged("dense"),
        "fused": distinct_articles(rankings.get("fused", [])),
        "final": distinct_articles(h.chunk.chunk_id for h in result.hits),
    }


def key_fact_covered(fact: str, quoted: str, language: Language) -> bool:
    """Most (>= 60 %) of the fact's content words appear in the quoted text."""
    wanted = set(tokens_for(language, fact, ar_prefixes=True, fr_analyzer=True))
    if not wanted:
        return False
    found = set(tokens_for(language, quoted, ar_prefixes=True, fr_analyzer=True))
    return len(wanted & found) / len(wanted) >= KEY_FACT_SHARE


def evaluate_entry(
    entry: GoldenEntry,
    answerer: Answerer,
    retriever: Retriever,
    cache: CandidateCache | None = None,
    digest: str = "",
    ungated: Answerer | None = None,
) -> EvalRow:
    """Retrieve and answer one golden question, reusing cached candidates if given.

    ``ungated`` (an answerer with threshold 0 and no scope check) answers questions the
    score gate or the scope check refused, to record whether generation would refuse them
    too; the threshold sweep needs it.
    """
    found = None
    key = ""
    if cache is not None:
        darija, rewrite = retriever.rewrite(entry.question)
        key = cache_key(
            entry.question,
            retriever.settings,
            rewrite.cache_text if rewrite else None,
            digest,
            arabizi=darija.is_arabizi,
        )
        found = cache.lookup(key, retriever.settings, digest)
    if found is None:
        found = retriever.candidates(entry.question)
        if cache is not None:
            # Filed under what was searched, which may differ from ``key`` (a fallback).
            cache.put(candidates_key(found, retriever.settings, digest), found)
    result = retriever.rerank(found)
    # A provider that times its calls (GeminiLLM) reports cached answers at the time of their
    # original call, so a rerun from the cache keeps the real latency.
    timed = hasattr(answerer.llm, "elapsed_ms")
    before = (getattr(answerer.llm, "elapsed_ms", 0.0), getattr(answerer.llm, "untimed", 0))
    start = time.perf_counter()
    answer = answerer.answer(entry.question, result)
    generate_ms: float | None = (time.perf_counter() - start) * 1000
    if timed:
        untimed = getattr(answerer.llm, "untimed", 0) > before[1]
        generate_ms = None if untimed else answerer.llm.elapsed_ms - before[0]  # type: ignore[attr-defined]
    if answer.refusal_kind == "unavailable":
        # No response at all (timeout, outage): a refusal row would score the outage. The run
        # stops; a rerun resumes here.
        reason = answer.attempts[-1].violations[0] if answer.attempts else "no response"
        msg = f"{entry.id}: {reason}"
        raise LLMStopError(msg)
    row = make_row(entry, result, answer)
    if answer.attempts and generate_ms is not None:  # the model was called
        row.timings_ms["generate"] = generate_ms
    match = answerer.scope_match(entry.question, result)
    row.scope_domain = match.domain.id if match else None
    row.scope_blocks = answerer.scope_blocks(match, result)
    weak = result.top_score is None or result.top_score < answerer.settings.refusal_threshold
    row.scope_refused = answer.refusal_kind == "out_of_scope" and not (row.looked_up or weak)
    gated = answer.refusal_kind in ("not_found", "rephrase", "out_of_scope")
    if not result.hits:
        row.generation_refused = True
    elif not gated:
        row.generation_refused = answer.refused
    elif ungated is not None:
        row.generation_refused = ungated.answer(entry.question, result).refused
    return row


def relabel(row: EvalRow, entry: GoldenEntry) -> EvalRow:
    """A saved row with the entry's current labels, and the ranks they give.

    Retrieval and answers do not depend on the labels, so a label fix (an expected article
    added or removed) needs no new reranking.
    """
    expected = list(entry.expected_articles)
    return replace(
        row,
        expected=expected,
        type=entry.type,
        status=entry.status,
        language=entry.language,
        ranks={k: first_rank(v, expected) for k, v in row.articles.items()},
        key_facts_total=len(entry.key_facts),
    )


def answer_json(answer: Answer) -> dict[str, Any]:
    """An accepted answer as JSON: paragraphs with their (printed) quotes and chunk ids."""
    return {
        "language": answer.answer_language.value,
        "paragraphs": [
            {
                "text": p.text,
                "citations": [
                    {"chunk_id": c, "quote": q} for c, q in zip(p.chunk_ids, p.quotes, strict=True)
                ],
            }
            for p in answer.paragraphs
        ],
    }


def make_row(entry: GoldenEntry, result: SearchResult, answer: Answer) -> EvalRow:
    """The row for one question from its search result and answer."""
    articles = _stage_articles(result)
    lookup_ids = {h.chunk.chunk_id for h in result.hits if h.lookup}
    fused = [c for c in result.rankings.get("fused", []) if c not in lookup_ids]
    candidates = [c for c in fused if c in result.candidate_scores]
    # Law-qualified, like the expected articles ("code-de-la-famille:171").
    cited = list(
        dict.fromkeys(
            chunk_article_key(answer.sources[n - 1].chunk_id)
            for p in answer.paragraphs
            for n in p.sources
        )
    )
    quoted = " ".join(q for p in answer.paragraphs for q in p.quotes)
    fact_language = Language.FR if entry.language == "fr" else Language.AR
    covered = sum(key_fact_covered(f, quoted, fact_language) for f in entry.key_facts)
    return EvalRow(
        id=entry.id,
        language=entry.language,
        type=entry.type,
        status=entry.status,
        question=entry.question,
        expected=entry.expected_articles,
        articles={k: v[:20] for k, v in articles.items()},
        ranks={k: first_rank(v, entry.expected_articles) for k, v in articles.items()},
        top_score=result.top_score,
        looked_up=bool(lookup_ids),
        is_darija=result.darija.is_darija,
        rewritten=result.rewritten is not None,
        rewrite_kinds=list(result.rewrite_kinds),
        fused_candidates=candidates,
        candidate_scores={c: result.candidate_scores[c] for c in candidates},
        chunk_articles={c: article_of(c) for c in candidates},
        refused=answer.refused,
        refusal_kind=answer.refusal_kind,
        attempts=len(answer.attempts),
        cited=cited if not answer.refused else [],
        key_facts_covered=covered if not answer.refused else 0,
        key_facts_total=len(entry.key_facts),
        answer=None if answer.refused else answer_json(answer),
        timings_ms=dict(result.timings_ms),
    )


# --- metrics --------------------------------------------------------------------------------


def _share(values: list[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def metrics(rows: list[EvalRow]) -> dict[str, float | int | None]:
    """Every metric over ``rows`` (None where it does not apply)."""
    answerable = [r for r in rows if r.answerable]
    unanswerable = [r for r in rows if not r.answerable]
    multi = [r for r in answerable if len(r.expected) > 1]
    answered = [r for r in answerable if not r.refused]
    cited = [a for r in answered for a in r.cited]
    facts = [(r.key_facts_covered, r.key_facts_total) for r in answered]
    out: dict[str, float | int | None] = {
        "questions": len(rows),
        "answerable": len(answerable),
        "no_answer": len(unanswerable),
        "mrr": (
            statistics.fmean(1 / r.ranks["final"] if r.ranks["final"] else 0.0 for r in answerable)
            if answerable
            else None
        ),
        "full_recall@5_multi": _share([r.full_recall() for r in multi]),
        "multi_questions": len(multi),
        # Three-way outcome of each answerable question: a correct answer cites an expected
        # article, a wrong answer cites none (the costly case for a legal tool), or a refusal.
        "answers_correct": sum(r.outcome == "correct" for r in answerable),
        "answers_wrong": sum(r.outcome == "wrong" for r in answerable),
        "answers_refused": sum(r.outcome == "refused" for r in answerable),
        "wrong_answer_rate": _share([r.outcome == "wrong" for r in answerable]),
        "correct_refusal_rate": _share([r.refused for r in unanswerable]),
        "false_refusal_rate": _share([r.refused for r in answerable]),
        "citation_accuracy": (
            sum(any(a == e for e in r.expected) for r in answered for a in r.cited) / len(cited)
            if cited
            else None
        ),
        "key_fact_coverage": (
            sum(c for c, _ in facts) / sum(t for _, t in facts)
            if sum(t for _, t in facts)
            else None
        ),
    }
    for stage, _ in STAGES_COMPARED:
        out[f"recall@5_{stage}"] = _share([r.recall(stage) for r in answerable])
    return out


def citation_breakdown(rows: list[EvalRow]) -> dict[str, int]:
    """Why cited articles (in answered, answerable questions) are not expected ones."""
    out = {"cited": 0, "expected": 0, "expected_lower_in_top5": 0, "expected_not_in_top5": 0}
    for row in rows:
        if not row.answerable or row.refused:
            continue
        for article in row.cited:
            out["cited"] += 1
            if article in row.expected:
                out["expected"] += 1
            elif row.recall("final"):
                out["expected_lower_in_top5"] += 1
            else:
                out["expected_not_in_top5"] += 1
    return out


def law_of(row: EvalRow) -> str:
    """The law a question is about: that of its first expected article ("none" if none)."""
    return row.expected[0].split(":", 1)[0] if row.expected else "none"


def grouped(
    rows: list[EvalRow], key: Callable[[EvalRow], str]
) -> dict[str, dict[str, float | int | None]]:
    """Metrics per group."""
    groups: dict[str, list[EvalRow]] = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return {name: metrics(group) for name, group in sorted(groups.items())}


def refused_at(row: EvalRow, threshold: float) -> bool:
    """Whether the question is refused at ``threshold``, end to end.

    The score gate refuses when nothing is retrieved or the top score is under the threshold
    (named articles bypass it); past the gate, the scope check refuses a strong out-of-scope
    match with no confident hit, then generation refuses as recorded in the row (rows
    without that record count as answered there).
    """
    if not row.looked_up and (row.top_score is None or row.top_score < threshold):
        return True
    return row.scope_blocks or bool(row.generation_refused)


def threshold_sweep(
    rows: list[EvalRow], thresholds: Iterable[float] = THRESHOLDS
) -> list[dict[str, object]]:
    """Correct and false refusal rates at each threshold, overall and per language.

    The rows record the top rerank score and whether generation refuses past the gate, so
    the sweep needs no new retrieval or generation.
    """
    answerable = [r for r in rows if r.answerable]
    languages = sorted({r.language for r in rows})
    sweep: list[dict[str, object]] = []
    for t in thresholds:
        sweep.append(
            {
                "threshold": t,
                "correct_refusal_rate": _share(
                    [refused_at(r, t) for r in rows if not r.answerable]
                ),
                "false_refusal_rate": _share([refused_at(r, t) for r in answerable]),
                "false_refusal_rate_non_darija": _share(
                    [refused_at(r, t) for r in answerable if r.language not in DARIJA_LANGUAGES]
                ),
                "darija_refused": _share(
                    [refused_at(r, t) for r in answerable if r.language in DARIJA_LANGUAGES]
                ),
                "by_language": {
                    lang: {
                        "correct_refusal_rate": _share(
                            [
                                refused_at(r, t)
                                for r in rows
                                if r.language == lang and not r.answerable
                            ]
                        ),
                        "false_refusal_rate": _share(
                            [refused_at(r, t) for r in answerable if r.language == lang]
                        ),
                    }
                    for lang in languages
                },
            }
        )
    return sweep


def candidate_recall(rows: list[EvalRow], candidates: int) -> float | None:
    """Recall@5 had only the first ``candidates`` fused candidates been reranked.

    Exact for a run that reranked at least ``candidates`` (the fused order does not depend
    on the candidate count); it ignores the stale-French counterpart added after reranking.
    """
    values = []
    for row in rows:
        if not row.answerable:
            continue
        if row.looked_up:
            values.append(row.recall("final"))
            continue
        pool = row.fused_candidates[:candidates]
        best = sorted(pool, key=lambda c: -row.candidate_scores[c])
        values.append(first_rank(distinct_articles(best[:K]), row.expected) is not None)
    return _share(values)


FALSE_REFUSAL_CAUSES = {
    "darija": "Darija question (Arabic script or Arabizi)",
    "out_of_scope": "refused by the scope check above the threshold (strong out-of-scope match)",
    "wrong_article": "expected article not in the top 5 (wrong article retrieved)",
    "low_score_correct": "expected article in the top 5, top rerank score below the threshold",
    "generation": "expected article in the top 5, refused after generation (citations)",
}


def false_refusal_cause(row: EvalRow) -> str:
    """Why an answerable question was refused (the first cause that applies)."""
    if row.scope_refused:
        return "out_of_scope"
    if row.language in DARIJA_LANGUAGES:
        return "darija"
    if not row.recall("final"):
        return "wrong_article"
    if row.refusal_kind in ("not_found", "rephrase", "out_of_scope"):
        return "low_score_correct"
    return "generation"


def expected_score(row: EvalRow) -> float | None:
    """Best rerank score of a chunk of an expected article, if one was reranked."""
    scores = [s for c, s in row.candidate_scores.items() if row.chunk_articles[c] in row.expected]
    return max(scores, default=None)


def false_refusals(rows: list[EvalRow], worst: int = 5) -> dict[str, object]:
    """False refusals by cause, language and type, and the worst ones in detail.

    The worst are the refused answerable questions whose expected article scored lowest
    (none reranked counts as lowest), each with its top-3 reranked chunks.
    """
    refused = [r for r in rows if r.answerable and r.refused]

    def counts(key: Callable[[EvalRow], str]) -> dict[str, int]:
        out: dict[str, int] = {}
        for row in refused:
            out[key(row)] = out.get(key(row), 0) + 1
        return dict(sorted(out.items()))

    def detail(row: EvalRow) -> dict[str, object]:
        top = sorted(row.candidate_scores.items(), key=lambda kv: -kv[1])[:3]
        return {
            "id": row.id,
            "language": row.language,
            "type": row.type,
            "question": row.question,
            "expected": row.expected,
            "cause": false_refusal_cause(row),
            "refusal_kind": row.refusal_kind,
            "expected_score": expected_score(row),
            "top3": [{"chunk_id": c, "article": row.chunk_articles[c], "score": s} for c, s in top],
        }

    def score_key(row: EvalRow) -> tuple[float, float, str]:
        best = expected_score(row)
        return (-1.0 if best is None else best, row.top_score or 0.0, row.id)

    ranked = sorted(refused, key=score_key)
    non_darija = [r for r in ranked if r.language not in DARIJA_LANGUAGES]
    return {
        "count": len(refused),
        "answerable": sum(r.answerable for r in rows),
        "by_cause": counts(false_refusal_cause),
        "by_language": counts(lambda r: r.language),
        "by_type": counts(lambda r: r.type),
        "by_language_and_cause": counts(lambda r: f"{r.language}/{false_refusal_cause(r)}"),
        "worst": [detail(r) for r in ranked[:worst]],
        "worst_non_darija": [detail(r) for r in non_darija[:worst]],
    }


def _load_rows(path: Path, fingerprint: dict[str, object]) -> dict[str, EvalRow]:
    """Rows saved by an interrupted run with the same settings; otherwise start the file."""
    header = json.dumps({"meta": fingerprint}, ensure_ascii=False, sort_keys=True)
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    if not lines or lines[0] != header:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(header + "\n", encoding="utf-8", newline="\n")
        return {}
    rows = [EvalRow(**json.loads(line)) for line in lines[1:] if line.strip()]
    return {r.id: r for r in rows}


# --- report ---------------------------------------------------------------------------------


@dataclass
class EvalReport:
    """A whole evaluation run."""

    created_at: str
    provisional: bool
    golden_total: int
    golden_reviewed: int
    golden_draft: int
    used: int
    include_drafts: bool
    include_unreviewed_lexicon: bool
    lexicon: str
    settings: dict[str, object]
    rows: list[EvalRow]
    peak_ram_mib: float | None = None
    label: str | None = None
    cache: dict[str, int] | None = None
    min_status: str = "reviewed"
    golden_ai_reviewed: int = 0
    languages: list[str] | None = None  # only these golden languages (--language)
    llm_usage: str | None = None  # calls and tokens of the answer model in this run

    def summary(self) -> dict[str, object]:
        """Every aggregate in the report."""
        return {
            "overall": metrics(self.rows),
            "by_language": grouped(self.rows, lambda r: r.language),
            "by_type": grouped(self.rows, lambda r: r.type),
            "by_law": grouped(self.rows, law_of),
            "threshold_sweep": threshold_sweep(self.rows),
            "candidate_recall@5": {
                str(n): candidate_recall(self.rows, n)
                for n in (5, 10, 15, 20, 30)
                if n <= int(str(self.settings["rerank_candidates"]))
            },
            "latency_ms": latency(self.rows),
            "false_refusals": false_refusals(self.rows),
            "citations": citation_breakdown(self.rows),
        }


def latency(rows: list[EvalRow]) -> dict[str, dict[str, float]]:
    """Median and p90 per stage (rerank over reranked questions only)."""
    out: dict[str, dict[str, float]] = {}
    stages = sorted({s for r in rows for s in r.timings_ms})
    for stage in [*stages, "total"]:
        if stage == "total":
            values = [sum(r.timings_ms.values()) for r in rows]
        elif stage == "rerank":
            values = [r.timings_ms.get(stage, 0.0) for r in rows if r.top_score is not None]
        else:
            values = [r.timings_ms.get(stage, 0.0) for r in rows]
        if values:
            out[stage] = {"median": statistics.median(values), "p90": percentile(values, 90)}
    return out


def run_eval(
    golden: GoldenSet,
    settings: Settings,
    retriever: Retriever,
    *,
    min_status: MinStatus = "reviewed",
    include_unreviewed_lexicon: bool,
    lexicon: str,
    limit: int | None = None,
    label: str | None = None,
    progress: Callable[[int, int], None] | None = None,
    cache: CandidateCache | None = None,
    rows_path: Path | None = None,
    languages: list[str] | None = None,
    llm: LLMProvider | None = None,
    ids: list[str] | None = None,
) -> EvalReport:
    """Evaluate the selected golden entries.

    With ``rows_path``, each finished row is appended there, and a run with the same
    settings resumes after the rows already saved (a timeout or crash loses nothing).
    ``languages`` keeps only the entries in those golden languages. ``llm`` writes the
    answers (default MockLLM); questions the score gate refused are still answered by
    MockLLM for the threshold sweep, which spends no quota.

    Raises:
        LLMStopError: When the answer model stops answering (daily quota, refused model,
            outage); the rows saved so far are kept for the rerun.
    """
    include_drafts = min_status == "draft"
    entries = golden.at_least(min_status, languages)
    if ids:
        entries = [e for e in entries if e.id in ids]
    entries = entries[:limit] if limit else entries
    answerer = Answerer(settings, retriever, llm or MockLLM())
    ungated = Answerer(
        settings.model_copy(update={"refusal_threshold": 0.0, "scope_file": None}),
        retriever,
        MockLLM(),
    )
    digest = manifest_digest(settings) if cache is not None else ""
    run_settings = {
        "embedder": retriever.embedder_name,
        "reranker": retriever.reranker_name,
        "rerank_candidates": settings.rerank_candidates,
        "rerank_pool_extra": settings.rerank_pool_extra,
        "rerank_query": settings.rerank_query,
        "rerank_pool_max": settings.rerank_pool_max,
        "rerank_max_tokens": settings.rerank_max_tokens,
        "top_k": settings.top_k,
        "refusal_threshold": settings.refusal_threshold,
        "scope": _scope_fingerprint(settings),
        "torch_threads": settings.torch_threads,
        "bm25_ar_prefixes": settings.bm25_ar_prefixes,
        "bm25_fr_analyzer": settings.bm25_fr_analyzer,
        # list-v1: a quote ending with a colon runs through the list it announces (rows from
        # before quoted the lead sentence only, so their key facts are stale).
        "llm": "mock-quotes-list-v1" if llm is None or llm.name == "mock" else llm.name,
        # v2: cited articles are law-qualified too (v1 rows compared bare cited numbers with
        # law-qualified expected articles, so citation accuracy read 0).
        "article_ids": "law-qualified-v2",
        "rewriter": retriever.rewriter.name if retriever.rewriter else "off",
    }
    fingerprint: dict[str, object] = {
        "settings": run_settings,
        "lexicon": lexicon,
        "drafts": include_drafts,
    }
    if min_status == "ai-reviewed":
        fingerprint["min_status"] = min_status
    saved = _load_rows(rows_path, fingerprint) if rows_path else {}
    rows = []
    for index, entry in enumerate(entries, start=1):
        row = saved.get(entry.id)
        if row is None or row.question != entry.question or row.generation_refused is None:
            row = evaluate_entry(entry, answerer, retriever, cache, digest, ungated)
            if rows_path:
                with rows_path.open("a", encoding="utf-8", newline="\n") as handle:
                    handle.write(json.dumps(asdict(row), ensure_ascii=False) + "\n")
        else:
            row = relabel(row, entry)  # a saved row takes the golden set's current labels
        rows.append(row)
        if progress:
            progress(index, len(entries))
    return EvalReport(
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        provisional=include_drafts or include_unreviewed_lexicon,
        golden_total=len(golden.entries),
        golden_reviewed=len(golden.reviewed),
        golden_draft=len(golden.entries) - len(golden.at_least("ai-reviewed")),
        used=len(rows),
        include_drafts=include_drafts,
        min_status=min_status,
        golden_ai_reviewed=sum(e.status == "ai-reviewed" for e in golden.entries),
        include_unreviewed_lexicon=include_unreviewed_lexicon,
        lexicon=lexicon,
        settings=run_settings,
        rows=rows,
        languages=sorted(languages) if languages else None,
        label=label,
        cache={"hits": cache.hits, "misses": cache.misses} if cache is not None else None,
    )


def _scope_fingerprint(settings: Settings) -> str:
    """The scope file's hash and the confident score ('off' without a scope file)."""
    path = settings.scope_file
    if path is None or not path.is_file():
        return "off"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    return f"{digest}@{settings.scope_confident_score}"


def _is_mock(settings: dict[str, object]) -> bool:
    return str(settings.get("llm", "mock")).startswith("mock")


def _llm_label(settings: dict[str, object]) -> str:
    """The answer model as the report names it."""
    return "MockLLM (extractive)" if _is_mock(settings) else f"`{settings['llm']}`"


def _citation_line(data: object) -> str:
    assert isinstance(data, dict)
    return (
        "The MockLLM cites one article, the top-1 reranked one, so citation accuracy here is "
        f"the top-1 precision of retrieval. Of {data['cited']} cited articles, "
        f"{data['expected']} are expected; {data['expected_lower_in_top5']} are not but the "
        "expected article is at rank 2-5 (a model choosing among the excerpts could cite "
        f"it); {data['expected_not_in_top5']} answer from a wrong top 5."
    )


def _pct(value: object) -> str:
    return "-" if value is None else f"{float(str(value)):.0%}"


def _num(value: object, digits: int = 3) -> str:
    return "-" if value is None else f"{float(str(value)):.{digits}f}"


def _render_false_refusals(data: object) -> list[str]:
    assert isinstance(data, dict)
    if not data["count"]:
        return ["## False refusals", "", "None.", ""]
    lines = [
        "## False refusals",
        "",
        f"{data['count']} of {data['answerable']} answerable questions refused.",
        "",
        "| Cause | n |",
        "|---|---|",
        *[f"| {FALSE_REFUSAL_CAUSES[k]} | {v} |" for k, v in data["by_cause"].items()],
        "",
        "By language: "
        + ", ".join(f"{k} {v}" for k, v in data["by_language"].items())
        + ". By type: "
        + ", ".join(f"{k} {v}" for k, v in data["by_type"].items())
        + ". By language and cause: "
        + ", ".join(f"{k} {v}" for k, v in data["by_language_and_cause"].items())
        + ".",
        "",
    ]
    for key, title in (
        ("worst", "Worst (lowest score of an expected article; '-' = not reranked)"),
        ("worst_non_darija", "Worst outside Darija"),
    ):
        lines += [
            f"{title}:",
            "",
            "| id | lang | question | expected (best score) | cause "
            "| top 3 reranked (article: score) |",
            "|---|---|---|---|---|---|",
        ]
        for d in data.get(key, []):
            top = "; ".join(f"{t['article']}: {t['score']:.3f}" for t in d["top3"]) or "-"
            lines.append(
                f"| {d['id']} | {d['language']} | {d['question'].replace('|', '/')} | "
                f"{', '.join(d['expected'])} ({_num(d['expected_score'])}) | {d['cause']} "
                f"| {top} |"
            )
        lines.append("")
    return lines


def _used_statuses(report: EvalReport) -> str:
    """Which golden statuses the run used, in words."""
    return {
        "reviewed": "human-reviewed only",
        "ai-reviewed": "AI-reviewed and human-reviewed",
    }.get(report.min_status, "every entry but the rejected")


def render(report: EvalReport) -> str:
    """The Markdown report."""
    s = report.summary()
    overall = s["overall"]
    assert isinstance(overall, dict)
    lines: list[str] = []
    if report.provisional:
        lines += [
            f"> **{PROVISIONAL}.** {report.golden_reviewed} of {report.golden_total} golden "
            f"entries reviewed ({report.golden_draft} draft); this run uses {report.used} "
            f"entries{' including drafts' if report.include_drafts else ''}"
            f"{' and the unreviewed Darija lexicon' if report.include_unreviewed_lexicon else ''}. "
            "Do not quote these numbers as results.",
            "",
        ]
    title = "Evaluation" + (f" ({report.label})" if report.label else "")
    st = report.settings
    lines += [
        f"# {title}",
        "",
        f"{report.created_at}. Golden set: {report.golden_reviewed} reviewed, "
        f"{report.golden_ai_reviewed} AI-reviewed, {report.golden_draft} other; "
        f"{report.used} used ({_used_statuses(report)}; {overall['answerable']} answerable, "
        f"{overall['no_answer']} no-answer)"
        + (f", only {', '.join(report.languages)} questions." if report.languages else "."),
        f"Embedder `{st['embedder']}`, reranker `{st['reranker']}` ({st['rerank_candidates']} "
        f"candidates, {st['rerank_max_tokens']} tokens, {st['torch_threads']} threads), top "
        f"{st['top_k']}, refusal threshold {st['refusal_threshold']}, scope check "
        f"{st.get('scope', 'off')}, answers: {_llm_label(st)}. "
        f"Darija lexicon: {report.lexicon}."
        + (f" Peak RAM {report.peak_ram_mib:,.0f} MiB." if report.peak_ram_mib else "")
        + (f" Answer model in this run: {report.llm_usage}." if report.llm_usage else "")
        + (
            f" Candidate cache: {report.cache['hits']} reused, {report.cache['misses']} computed."
            if report.cache
            else ""
        ),
        "",
        "## Retrieval (answerable questions)",
        "",
        "| Retriever | Recall@5 |",
        "|---|---|",
    ]
    for stage, name in STAGES_COMPARED:
        lines.append(f"| {name} | {_pct(overall[f'recall@5_{stage}'])} |")
    lines += [
        "",
        f"MRR (final) {_num(overall['mrr'])}; all expected articles in the top 5 for "
        f"multi-article questions: {_pct(overall['full_recall@5_multi'])} of "
        f"{overall['multi_questions']}.",
        "",
    ]
    for title_, key in (
        ("By language", "by_language"),
        ("By type", "by_type"),
        ("By law (the law of the expected articles; none = no-answer)", "by_law"),
    ):
        groups = s[key]
        assert isinstance(groups, dict)
        lines += [
            f"## {title_}",
            "",
            "| Group | n | Recall@5 | BM25 | Dense | MRR | Correct refusal | False refusal "
            "| Citation acc. | Key facts |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, m in groups.items():
            lines.append(
                f"| {name} | {m['questions']} | {_pct(m['recall@5_final'])} | "
                f"{_pct(m['recall@5_bm25'])} | {_pct(m['recall@5_dense'])} | {_num(m['mrr'])} | "
                f"{_pct(m['correct_refusal_rate'])} | {_pct(m['false_refusal_rate'])} | "
                f"{_pct(m['citation_accuracy'])} | {_pct(m['key_fact_coverage'])} |"
            )
        lines.append("")
    kinds: dict[str, int] = {}
    for r in report.rows:
        if r.refused:
            kinds[str(r.refusal_kind)] = kinds.get(str(r.refusal_kind), 0) + 1
    lines += [
        "## Answers",
        "",
        f"Answerable questions ({overall['answerable']}): **{overall['answers_correct']} correct "
        f"answers** (an expected article cited), **{overall['answers_wrong']} wrong answers** "
        f"(no expected article cited; {_pct(overall['wrong_answer_rate'])}), "
        f"{overall['answers_refused']} refused.",
        "Correct refusal rate (no-answer questions refused): "
        f"{_pct(overall['correct_refusal_rate'])}. False refusal rate (answerable questions "
        f"refused): {_pct(overall['false_refusal_rate'])}. "
        f"Refusals by kind: {', '.join(f'{k} {v}' for k, v in sorted(kinds.items())) or 'none'}.",
        "Citation accuracy (cited articles that are expected): "
        f"{_pct(overall['citation_accuracy'])}. "
        f"Key-fact coverage (lexical proxy on the printed quotes"
        f"{'; MockLLM quotes one sentence' if _is_mock(st) else ''}): "
        f"{_pct(overall['key_fact_coverage'])}.",
        "",
        _citation_line(s["citations"]),
        "",
        *_render_false_refusals(s["false_refusals"]),
        "## Refusal threshold sweep (end to end with the MockLLM; named articles bypass it)"
        if _is_mock(st)
        else "## Refusal threshold sweep (questions the threshold refused are answered by "
        "MockLLM, the others by the answer model; named articles bypass it)",
        "",
        "| Threshold | Correct refusal | False refusal | False refusal (excl. Darija) "
        "| Darija refused |",
        "|---|---|---|---|---|",
    ]
    sweep = s["threshold_sweep"]
    assert isinstance(sweep, list)
    for row in sweep:
        lines.append(
            f"| {row['threshold']} | {_pct(row['correct_refusal_rate'])} | "
            f"{_pct(row['false_refusal_rate'])} | {_pct(row['false_refusal_rate_non_darija'])} | "
            f"{_pct(row['darija_refused'])} |"
        )
    languages = list(sweep[0]["by_language"]) if sweep else []
    lines += [
        "",
        "By language (correct refusal / false refusal; '-' = no such questions):",
        "",
        "| Threshold | " + " | ".join(languages) + " |",
        "|---|" + "---|" * len(languages),
    ]
    for row in sweep:
        by_language = row["by_language"]
        assert isinstance(by_language, dict)
        cells = [
            f"{_pct(v['correct_refusal_rate'])} / {_pct(v['false_refusal_rate'])}"
            for v in by_language.values()
        ]
        lines.append(f"| {row['threshold']} | " + " | ".join(cells) + " |")
    cands = s["candidate_recall@5"]
    assert isinstance(cands, dict)
    lines += [
        "",
        "## Reranked candidates (Recall@5 if only the first N fused candidates were reranked)",
        "",
        "| N | " + " | ".join(cands) + " |",
        "|---|" + "---|" * len(cands),
        "| Recall@5 | " + " | ".join(_pct(v) for v in cands.values()) + " |",
        "",
        "## Latency (ms; rerank over reranked questions only)",
        "",
        "| Stage | Median | p90 |",
        "|---|---|---|",
    ]
    lat = s["latency_ms"]
    assert isinstance(lat, dict)
    for stage, v in lat.items():
        lines.append(f"| {stage} | {v['median']:.0f} | {v['p90']:.0f} |")
    lines += [
        "",
        "## Questions",
        "",
        "| id | lang | type | expected | top 5 articles | rank | top score | outcome |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in report.rows:
        outcome = (
            f"refused ({r.refusal_kind})" if r.refused else "cited " + (", ".join(r.cited) or "-")
        )
        lines.append(
            f"| {r.id} | {r.language} | {r.type} | {', '.join(r.expected) or '-'} | "
            f"{', '.join(r.articles['final'][:K]) or '-'} | {r.ranks['final'] or '-'} | "
            f"{_num(r.top_score)} | {outcome} |"
        )
    return "\n".join(lines) + "\n"


def write_report(report: EvalReport, out_dir: Path) -> tuple[Path, Path]:
    """Write ``eval[-label].md`` and ``.json`` (summary + rows without candidate scores)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = "eval" + (f"-{report.label}" if report.label else "")
    md, js = out_dir / f"{stem}.md", out_dir / f"{stem}.json"
    md.write_text(render(report), encoding="utf-8", newline="\n")
    rows = []
    for row in report.rows:
        data = asdict(row)
        for heavy in ("candidate_scores", "fused_candidates", "chunk_articles"):
            data.pop(heavy)
        data["articles"] = {k: v[:K] for k, v in row.articles.items()}
        rows.append(data)
    payload = {
        **{k: v for k, v in asdict(report).items() if k != "rows"},
        "summary": report.summary(),
        "rows": rows,
    }
    js.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    return md, js
