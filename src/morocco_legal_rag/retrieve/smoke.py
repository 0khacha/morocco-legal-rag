"""Retrieval smoke set: a dozen queries run with and without the BM25 analyzers.

For each query it records where the expected article first appears (in the final results,
in BM25 alone and in dense alone), the top rerank score and the latency per stage. Queries
with no answer in the corpus (``expected: []``) show what the top score looks like when
nothing is relevant, for the refusal threshold of phase 5.
"""

from __future__ import annotations

import json
import statistics
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from morocco_legal_rag.article_ref import chunk_article_key, split_article_key
from morocco_legal_rag.config import Settings
from morocco_legal_rag.index.models import Embedder, Reranker
from morocco_legal_rag.index.store import Bm25Index, build_bm25
from morocco_legal_rag.retrieve.search import STAGES, Retriever, SearchResult
from morocco_legal_rag.schemas import Language

RECALL_AT = 5


@dataclass(frozen=True)
class SmokeQuery:
    """One smoke-set query."""

    id: str
    kind: str
    query: str
    expected: list[str]


@dataclass
class SmokeRow:
    """The outcome of one query."""

    id: str
    kind: str
    query: str
    expected: list[str]
    rank: int | None
    bm25_rank: int | None
    dense_rank: int | None
    top_score: float | None
    top_hit: str | None
    timings_ms: dict[str, float]

    @property
    def latency_ms(self) -> float:
        """Total time over all stages."""
        return sum(self.timings_ms.values())


@dataclass
class SmokeRun:
    """The smoke set under one BM25 configuration."""

    label: str
    bm25_ar_prefixes: bool
    bm25_fr_analyzer: bool
    rows: list[SmokeRow] = field(default_factory=list)

    def recall(self, attr: str, k: int = RECALL_AT) -> float:
        """Share of answerable queries whose expected article is within rank ``k``."""
        answerable = [r for r in self.rows if r.expected]
        if not answerable:
            return 0.0
        found = [r for r in answerable if (rank := getattr(r, attr)) is not None and rank <= k]
        return len(found) / len(answerable)

    def median_ms(self, stage: str) -> float:
        """Median latency of one stage over every query."""
        return statistics.median(r.timings_ms.get(stage, 0.0) for r in self.rows)

    def rerank_ms(self) -> list[float]:
        """Rerank latency of the queries that were reranked (named articles are not)."""
        return [r.timings_ms.get("rerank", 0.0) for r in self.rows if r.top_score is not None]

    def rerank_stats(self) -> tuple[float, float] | None:
        """Median and 90th percentile of :meth:`rerank_ms`, or None if nothing was reranked."""
        times = self.rerank_ms()
        if not times:
            return None
        return statistics.median(times), percentile(times, 90)


@dataclass
class SmokeReport:
    """Every run of the smoke set."""

    embedder: str
    reranker: str
    rerank_candidates: int
    top_k: int
    runs: list[SmokeRun]

    def summary(self) -> str:
        """A few lines for the terminal."""
        lines = []
        for run in self.runs:
            lines.append(
                f"{run.label}: recall@{RECALL_AT} final {run.recall('rank'):.0%}, "
                f"BM25 {run.recall('bm25_rank'):.0%}, dense {run.recall('dense_rank'):.0%}; "
                "median ms "
                + ", ".join(f"{s} {run.median_ms(s):.0f}" for s in STAGES)
                + f"; {_rerank_line(run)}"
            )
        return "\n".join(lines)


def percentile(values: list[float], q: float) -> float:
    """The ``q``-th percentile with linear interpolation between closest ranks."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _rerank_line(run: SmokeRun) -> str:
    stats = run.rerank_stats()
    if stats is None:
        return "nothing reranked"
    count = len(run.rerank_ms())
    return f"rerank median {stats[0]:.0f} ms, p90 {stats[1]:.0f} ms over {count} reranked queries"


def load_smoke_set(path: Path) -> list[SmokeQuery]:
    """Read the smoke-set YAML."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [
        SmokeQuery(
            q["id"],
            q["kind"],
            q["query"],
            [":".join(split_article_key(str(a))) for a in q["expected"]],
        )
        for q in data["queries"]
    ]


def run_smoke(
    queries: list[SmokeQuery],
    settings: Settings,
    embedder: Embedder,
    reranker: Reranker,
    *,
    retriever: Retriever | None = None,
) -> SmokeReport:
    """Run the smoke set with the analyzers on and off.

    The on-disk index (built with ``settings``) is used for the configured analyzers; the
    other configuration gets temporary BM25 indexes over the same chunks. Dense search and
    reranking are shared. Pass an open ``retriever`` to reuse it (it is left open).
    """
    configured = (settings.bm25_ar_prefixes, settings.bm25_fr_analyzer)
    configs = [(True, True), (False, False)]
    report = SmokeReport(
        embedder=embedder.name,
        reranker=reranker.name,
        rerank_candidates=settings.rerank_candidates,
        top_k=settings.top_k,
        runs=[],
    )
    base = retriever or Retriever.open(settings, embedder, reranker)
    try:
        base.search(queries[0].query)  # warm-up: first calls load and compile model kernels
        with tempfile.TemporaryDirectory() as tmp:
            for ar_prefixes, fr_analyzer in configs:
                label = "analyzers on" if ar_prefixes else "analyzers off"
                run = SmokeRun(label, ar_prefixes, fr_analyzer)
                current = base
                if (ar_prefixes, fr_analyzer) != configured:
                    folder = Path(tmp) / label.replace(" ", "_")
                    chunks = list(base.chunks.values())
                    build_bm25(chunks, folder, ar_prefixes=ar_prefixes, fr_analyzer=fr_analyzer)
                    current = Retriever(
                        settings.model_copy(
                            update={
                                "bm25_ar_prefixes": ar_prefixes,
                                "bm25_fr_analyzer": fr_analyzer,
                            }
                        ),
                        chunks,
                        {lang: Bm25Index.load(folder, lang) for lang in Language},
                        base.client,
                        embedder,
                        reranker,
                        base.lexicon,
                    )
                run.rows = [_row(q, current.search(q.query)) for q in queries]
                report.runs.append(run)
    finally:
        if retriever is None:
            base.close()
    return report


def _row(query: SmokeQuery, result: SearchResult) -> SmokeRow:
    article = chunk_article_key

    def first(ids: list[str]) -> int | None:
        return next(
            (i for i, cid in enumerate(ids, start=1) if article(cid) in query.expected), None
        )

    bm25 = [
        r for name, ids in result.rankings.items() if name.startswith("bm25") for r in [first(ids)]
    ]
    found_bm25 = [r for r in bm25 if r is not None]
    return SmokeRow(
        id=query.id,
        kind=query.kind,
        query=query.query,
        expected=query.expected,
        rank=first([h.chunk.chunk_id for h in result.hits]),
        bm25_rank=min(found_bm25) if found_bm25 else None,
        dense_rank=min(
            (
                r
                for n in ("dense", "dense_rewritten")
                if (r := first(result.rankings.get(n, []))) is not None
            ),
            default=None,
        ),
        top_score=result.top_score,
        top_hit=result.hits[0].chunk.chunk_id if result.hits else None,
        timings_ms=dict(result.timings_ms),
    )


def write_smoke_report(report: SmokeReport, path: Path) -> None:
    """Write the report as Markdown (``path``) and JSON (same name, ``.json``)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(report)
    path.with_suffix(".json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    lines = [
        "# Retrieval smoke set",
        "",
        f"Embedder `{report.embedder}`, reranker `{report.reranker}`, "
        f"{report.rerank_candidates} reranked candidates, top {report.top_k}.",
        "",
        "Rank: first position of an expected article (final results / BM25 alone / dense "
        "alone; `-` = not found). Latency is per query, in milliseconds.",
        "",
    ]
    for run in report.runs:
        lines += [
            f"## {run.label}",
            "",
            f"Recall@{RECALL_AT}: final {run.recall('rank'):.0%}, "
            f"BM25 {run.recall('bm25_rank'):.0%}, "
            f"dense {run.recall('dense_rank'):.0%}. Median ms: "
            + ", ".join(f"{s} {run.median_ms(s):.0f}" for s in STAGES)
            + f"; {_rerank_line(run)}.",
            "",
            "| Query | Kind | Expected | Rank | BM25 | Dense | Top score | Top hit | Latency ms |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for row in run.rows:
            lines.append(
                f"| {row.query} | {row.kind} | {', '.join(row.expected) or 'none'} "
                f"| {_dash(row.rank)} | {_dash(row.bm25_rank)} | {_dash(row.dense_rank)} "
                f"| {'-' if row.top_score is None else f'{row.top_score:.3f}'} "
                f"| `{row.top_hit}` | {row.latency_ms:.0f} |"
            )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def _dash(value: int | None) -> str:
    return "-" if value is None else str(value)
