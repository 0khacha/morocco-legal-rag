"""Hybrid search: direct article lookup, BM25, dense, reciprocal rank fusion, reranking.

Stages, each timed (milliseconds in :attr:`SearchResult.timings_ms`):

1. ``lookup``: articles named in the query ("المادة 39", "art. 16 bis") are fetched by
   article number, in both languages (Arabic first), and always returned first.
2. ``bm25``: only on the index of the query's script (Arabic script → AR, Latin → FR,
   mixed → both).
3. ``dense``: the query embedding against every chunk, both languages.
4. ``fusion``: reciprocal rank fusion of the BM25 and dense rankings, ``1 / (rrf_k + rank)``.
5. ``rerank``: the cross-encoder scores the top ``rerank_candidates`` fused chunks (and the
   looked-up ones); the best ``top_k`` are kept.

A French hit whose text may be stale (``fr_version_mismatch``) brings its Arabic
counterpart in just before it, since answers must rely on the Arabic text.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from morocco_legal_rag.article_ref import find_article_refs
from morocco_legal_rag.chunking.build import read_chunks
from morocco_legal_rag.config import Settings
from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.index.models import Embedder, Reranker
from morocco_legal_rag.index.store import (
    COLLECTION,
    Bm25Index,
    check_manifest,
    chunk_files,
    read_manifest,
)
from morocco_legal_rag.lang.script import Script, detect_script
from morocco_legal_rag.schemas import Chunk, Language

if TYPE_CHECKING:
    from qdrant_client import QdrantClient

STAGES: tuple[str, ...] = ("lookup", "bm25", "dense", "fusion", "rerank")


@dataclass(frozen=True)
class Hit:
    """One returned chunk and how it was found.

    Attributes:
        chunk: The chunk.
        score: Reranker score in [0, 1] (None for a chunk added as a stale-French substitute
            without being reranked).
        lookup: Found by direct article lookup.
        bm25_rank: 1-based rank in its language's BM25 results, if found there.
        dense_rank: 1-based rank in the dense results, if found there.
        rrf: Fused score.
        added_for: For an Arabic chunk added because a stale French chunk was retrieved,
            that French chunk's ID.
    """

    chunk: Chunk
    score: float | None
    lookup: bool = False
    bm25_rank: int | None = None
    dense_rank: int | None = None
    rrf: float = 0.0
    added_for: str | None = None


@dataclass
class SearchResult:
    """The outcome of one search."""

    query: str
    script: Script
    article_refs: list[str]
    bm25_languages: list[str]
    hits: list[Hit]
    top_score: float | None = None
    timings_ms: dict[str, float] = field(default_factory=dict)
    rankings: dict[str, list[str]] = field(default_factory=dict)

    @property
    def total_ms(self) -> float:
        """Time spent in all stages."""
        return sum(self.timings_ms.values())


def rrf_scores(rankings: list[list[str]], k: int) -> dict[str, float]:
    """Reciprocal rank fusion: sum of ``1 / (k + rank)`` over the rankings with the ID."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return scores


def bm25_languages(script: Script) -> list[Language]:
    """BM25 indexes to search for a query script."""
    if script == "ar":
        return [Language.AR]
    if script == "fr":
        return [Language.FR]
    return [Language.AR, Language.FR]


class Retriever:
    """Searches an index built by :func:`~morocco_legal_rag.index.store.build_index`."""

    def __init__(
        self,
        settings: Settings,
        chunks: list[Chunk],
        bm25: dict[Language, Bm25Index],
        client: QdrantClient,
        embedder: Embedder,
        reranker: Reranker,
    ) -> None:
        """Use already loaded chunks and indexes (see :meth:`open`)."""
        self.settings = settings
        self.chunks = {c.chunk_id: c for c in chunks}
        self._by_article: dict[str, list[Chunk]] = {}
        for chunk in chunks:
            self._by_article.setdefault(chunk.metadata.article_number, []).append(chunk)
        self._bm25 = bm25
        self.client = client
        self._embedder = embedder
        self._reranker = reranker

    @classmethod
    def open(
        cls,
        settings: Settings,
        embedder: Embedder,
        reranker: Reranker,
        client: QdrantClient | None = None,
    ) -> Retriever:
        """Open the index, after checking it matches the current chunks and settings.

        Raises:
            IndexUnavailableError: If the index is missing or stale.
        """
        from qdrant_client import QdrantClient

        manifest = read_manifest(settings.index_dir)
        check_manifest(
            manifest,
            files=chunk_files(settings.processed_dir),
            embedder=embedder.name,
            ar_prefixes=settings.bm25_ar_prefixes,
            fr_analyzer=settings.bm25_fr_analyzer,
        )
        chunks = read_chunks(settings.index_dir / "chunks.jsonl")
        bm25 = {lang: Bm25Index.load(settings.index_dir, lang) for lang in Language}
        client = client or QdrantClient(path=str(settings.qdrant_path))
        return cls(settings, chunks, bm25, client, embedder, reranker)

    def close(self) -> None:
        """Release the Qdrant client."""
        self.client.close()

    def lookup(self, article_numbers: list[str]) -> list[Chunk]:
        """Every chunk of the named articles: per article, Arabic parts then French parts."""
        found: list[Chunk] = []
        for number in dict.fromkeys(article_numbers):
            parts = self._by_article.get(number, [])
            found += sorted(parts, key=lambda c: (c.metadata.language is not Language.AR, c.part))
        return found

    def search(
        self, query: str, *, top_k: int | None = None, rerank_candidates: int | None = None
    ) -> SearchResult:
        """Run every stage on ``query``.

        Args:
            query: The user's question (French, Arabic or Darija).
            top_k: Results kept after reranking, besides looked-up articles.
            rerank_candidates: Fused candidates sent to the reranker.

        Returns:
            Looked-up chunks first, then the best reranked chunks.
        """
        top_k = top_k or self.settings.top_k
        rerank_candidates = rerank_candidates or self.settings.rerank_candidates
        top_n = self.settings.retrieve_top_n
        timings: dict[str, float] = {}
        script = detect_script(query)

        with _timer(timings, "lookup"):
            refs = [r.number for r in find_article_refs(query)]
            looked_up = self.lookup(refs)

        languages = bm25_languages(script)
        with _timer(timings, "bm25"):
            bm25_ranks: dict[str, int] = {}
            rankings: list[list[str]] = []
            named: dict[str, list[str]] = {}
            for language in languages:
                tokens = tokens_for(
                    language,
                    query,
                    ar_prefixes=self.settings.bm25_ar_prefixes,
                    fr_analyzer=self.settings.bm25_fr_analyzer,
                )
                ranking = [cid for cid, _ in self._bm25[language].search(tokens, top_n)]
                bm25_ranks.update({cid: i for i, cid in enumerate(ranking, start=1)})
                rankings.append(ranking)
                named[f"bm25_{language.value}"] = ranking

        with _timer(timings, "dense"):
            vector = self._embedder.encode([query])[0].tolist()
            points = self.client.query_points(COLLECTION, query=vector, limit=top_n).points
            dense = [str((p.payload or {})["chunk_id"]) for p in points]
            dense_ranks = {cid: i for i, cid in enumerate(dense, start=1)}

        with _timer(timings, "fusion"):
            fused = rrf_scores([*rankings, dense], self.settings.rrf_k)
            ordered = sorted(fused, key=lambda cid: (-fused[cid], cid))
            lookup_ids = [c.chunk_id for c in looked_up]
            candidates = [cid for cid in ordered if cid not in set(lookup_ids)]
            candidates = candidates[:rerank_candidates]

        with _timer(timings, "rerank"):
            to_score = lookup_ids + candidates
            scores = self._reranker.score(query, [self.chunks[cid].embed_text for cid in to_score])
            score_of = dict(zip(to_score, scores, strict=True))

        def hit(cid: str, *, lookup: bool = False) -> Hit:
            return Hit(
                chunk=self.chunks[cid],
                score=score_of.get(cid),
                lookup=lookup,
                bm25_rank=bm25_ranks.get(cid),
                dense_rank=dense_ranks.get(cid),
                rrf=fused.get(cid, 0.0),
            )

        best = sorted(candidates, key=lambda cid: (-score_of[cid], -fused[cid], cid))[:top_k]
        hits = [hit(cid, lookup=True) for cid in lookup_ids] + [hit(cid) for cid in best]
        return SearchResult(
            query=query,
            script=script,
            article_refs=refs,
            bm25_languages=[lang.value for lang in languages],
            hits=self._with_arabic_for_stale_french(hits, score_of),
            top_score=max(scores, default=None),
            timings_ms=timings,
            rankings={**named, "dense": dense, "fused": ordered[:top_n]},
        )

    def _with_arabic_for_stale_french(
        self, hits: list[Hit], score_of: dict[str, float]
    ) -> list[Hit]:
        present = {h.chunk.chunk_id for h in hits}
        result: list[Hit] = []
        for current in hits:
            chunk = current.chunk
            stale = chunk.metadata.language is Language.FR and chunk.metadata.fr_version_mismatch
            arabic = chunk.aligned_counterpart_id or next(iter(chunk.counterpart_ids), None)
            if stale and arabic is not None and arabic not in present and arabic in self.chunks:
                result.append(
                    Hit(self.chunks[arabic], score_of.get(arabic), added_for=chunk.chunk_id)
                )
                present.add(arabic)
            result.append(current)
        return result


def format_result(result: SearchResult, *, verbose: bool = False) -> str:
    """Plain-text rendering of a search, for the terminal."""
    lines = []
    if verbose:
        refs = ", ".join(result.article_refs) or "none"
        lines += [
            f"query: {result.query}",
            f"script: {result.script}; BM25 on: {', '.join(result.bm25_languages)}; "
            f"article references: {refs}",
            "latency (ms): "
            + ", ".join(f"{s} {result.timings_ms.get(s, 0.0):.1f}" for s in STAGES)
            + f", total {result.total_ms:.1f}",
            f"top rerank score: {_fmt(result.top_score)}",
            "",
        ]
    for rank, hit in enumerate(result.hits, start=1):
        meta = hit.chunk.metadata
        how = "lookup" if hit.lookup else f"added for {hit.added_for}" if hit.added_for else ""
        line = f"{rank:>2}. {hit.chunk.chunk_id}  score {_fmt(hit.score)}"
        if verbose:
            line += (
                f"  bm25 #{hit.bm25_rank or '-'}  dense #{hit.dense_rank or '-'}  rrf {hit.rrf:.4f}"
            )
        if how:
            line += f"  [{how}]"
        if meta.fr_version_mismatch and meta.language is Language.FR:
            line += "  [French text may be outdated]"
        lines.append(line)
        snippet = " ".join(hit.chunk.text.split())
        lines.append(f"    {snippet[:160]}{'…' if len(snippet) > 160 else ''}")
    if not result.hits:
        lines.append("no results")
    return "\n".join(lines)


def _fmt(score: float | None) -> str:
    return "-" if score is None else f"{score:.3f}"


@contextmanager
def _timer(timings: dict[str, float], stage: str) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:
        timings[stage] = (time.perf_counter() - start) * 1000.0
