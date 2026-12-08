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
from collections import OrderedDict
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

from morocco_legal_rag.article_ref import find_article_refs
from morocco_legal_rag.config import Settings
from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.index.models import Embedder, Reranker
from morocco_legal_rag.index.store import (
    COLLECTION,
    Bm25Index,
    LawsBm25,
    check_manifest,
    chunk_files,
    read_index_chunks,
    read_manifest,
)
from morocco_legal_rag.lang.darija import DarijaAnalysis, Lexicon, analyze
from morocco_legal_rag.lang.script import Script, detect_script
from morocco_legal_rag.retrieve.laws import LawAliases, is_bare_article_query
from morocco_legal_rag.retrieve.rewrite import (
    QueryRewriter,
    Rewrite,
    make_rewriter,
    rewrite_query,
)
from morocco_legal_rag.schemas import Chunk, Language

if TYPE_CHECKING:
    from qdrant_client import QdrantClient

STAGES: tuple[str, ...] = ("rewrite", "lookup", "bm25", "embed", "dense", "fusion", "rerank")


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
    darija: DarijaAnalysis = field(default_factory=lambda: DarijaAnalysis(is_darija=False))
    candidate_scores: dict[str, float] = field(default_factory=dict)
    """Rerank score of every reranked candidate (in fused order), for evaluation."""
    rewritten: str | None = None
    """The rewrite searched alongside the query (see :mod:`~.rewrite`), if any."""
    rewrite_kinds: list[str] = field(default_factory=list)
    rewrite_queries: list[str] = field(default_factory=list)
    """Every rewritten query searched (main first); more than one with an LLM rewriter."""
    rewrite_fr: str | None = None
    """The French rewrite, shown with a French answer."""
    named_laws: list[str] = field(default_factory=list)
    """Laws the query names (see :mod:`~.laws`): lookup and candidates are restricted to them."""
    ambiguous_articles: dict[str, list[str]] = field(default_factory=dict)
    """Article numbers the query asks for alone that several laws have (number -> law ids)."""

    @property
    def total_ms(self) -> float:
        """Time spent in all stages."""
        return sum(self.timings_ms.values())


@dataclass
class Candidates:
    """Everything before reranking, for one query (JSON-serialisable, see :mod:`~.cache`)."""

    query: str
    script: Script
    article_refs: list[str]
    bm25_languages: list[str]
    rankings: dict[str, list[str]]
    fused: dict[str, float]
    darija: DarijaAnalysis
    timings_ms: dict[str, float] = field(default_factory=dict)
    rewritten: str | None = None
    rewrite_kinds: list[str] = field(default_factory=list)
    rewrite_queries: list[str] = field(default_factory=list)
    rewrite_fr: str | None = None

    @property
    def queries(self) -> list[str]:
        """The original query, then every rewrite searched with it."""
        rewrites = self.rewrite_queries or ([self.rewritten] if self.rewritten else [])
        return [self.query, *rewrites]

    def to_json(self) -> dict[str, object]:
        """A plain dict for the cache file."""
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Candidates:
        """Read back :meth:`to_json`.

        Entries written before query rewriting searched the Darija rewrite only.
        """
        darija = DarijaAnalysis(**data["darija"])
        if "rewritten" not in data:
            data = {
                **data,
                "rewritten": darija.rewritten,
                "rewrite_kinds": ["darija"] if darija.rewritten else [],
            }
        return cls(**{**data, "darija": darija})


def rrf_scores(rankings: list[list[str]], k: int) -> dict[str, float]:
    """Reciprocal rank fusion: sum of ``1 / (k + rank)`` over the rankings with the ID."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return scores


def _suffix(index: int) -> str:
    """Ranking-name suffix of the ``index``-th query: "", "_rewritten", "_rewritten2"..."""
    if index == 0:
        return ""
    return "_rewritten" if index == 1 else f"_rewritten{index}"


def _query_index(name: str) -> int:
    """Which query a ranking name belongs to (inverse of :func:`_suffix`)."""
    _, _, tail = name.partition("_rewritten")
    if "_rewritten" not in name:
        return 0
    return int(tail) if tail else 1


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
        bm25: Mapping[Language, Bm25Index | LawsBm25],
        client: QdrantClient,
        embedder: Embedder,
        reranker: Reranker,
        lexicon: Lexicon | None = None,
        rewriter: QueryRewriter | None = None,
        law_aliases: LawAliases | None = None,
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
        self.lexicon = lexicon
        self.rewriter = rewriter
        self.law_aliases = law_aliases
        self._vectors: OrderedDict[str, Any] = OrderedDict()

    def encode(self, queries: list[str]) -> list[Any]:
        """The query vectors, from the embedding cache when a query was seen recently.

        Keeps ``EMBEDDING_CACHE_SIZE`` vectors, least recently used out (0: no cache).
        """
        size = self.settings.embedding_cache_size
        missing = [q for q in dict.fromkeys(queries) if q not in self._vectors]
        fresh = dict(zip(missing, self._embedder.encode(missing), strict=True)) if missing else {}
        vectors = [fresh[q] if q in fresh else self._vectors[q] for q in queries]
        if size > 0:
            for query, vector in zip(queries, vectors, strict=True):
                self._vectors[query] = vector
                self._vectors.move_to_end(query)
            while len(self._vectors) > size:
                self._vectors.popitem(last=False)
        return vectors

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
            IndexUnavailableError: If the index is missing, stale, or built with the
                other kind of models (fake or real).
        """
        from qdrant_client import QdrantClient

        if embedder.fake != reranker.fake:
            msg = "the embedder and the reranker must both be real or both be fake"
            raise ValueError(msg)
        manifest = read_manifest(settings.index_dir)
        check_manifest(
            manifest,
            files=chunk_files(settings.processed_dir),
            embedder=embedder.name,
            ar_prefixes=settings.bm25_ar_prefixes,
            fr_analyzer=settings.bm25_fr_analyzer,
            fake=embedder.fake,
        )
        chunks = read_index_chunks(settings.index_dir)
        bm25 = {lang: LawsBm25.load(settings.index_dir, manifest.laws, lang) for lang in Language}
        client = client or QdrantClient(path=str(settings.qdrant_path))
        lexicon = (
            Lexicon.load(settings.darija_lexicon) if settings.darija_lexicon.is_file() else None
        )
        aliases = (
            LawAliases.load(settings.law_aliases, {c.metadata.law_id for c in chunks})
            if settings.law_aliases.is_file()
            else None
        )
        return cls(
            settings,
            chunks,
            bm25,
            client,
            embedder,
            reranker,
            lexicon,
            make_rewriter(settings),
            aliases,
        )

    @property
    def embedder_name(self) -> str:
        """The embedder's model id."""
        return self._embedder.name

    @property
    def reranker_name(self) -> str:
        """The reranker's model id."""
        return self._reranker.name

    def rewrite(self, query: str) -> tuple[DarijaAnalysis, Rewrite | None]:
        """The Darija analysis of ``query`` and the rewrite searched alongside it."""
        return rewrite_query(query, self.lexicon, self.rewriter)

    def close(self) -> None:
        """Release the Qdrant client."""
        self.client.close()

    def lookup(self, article_numbers: list[str], law_ids: set[str] | None = None) -> list[Chunk]:
        """Every chunk of the named articles, in ``law_ids`` if given.

        Per article and law: Arabic parts, then French parts.
        """
        found: list[Chunk] = []
        for number in dict.fromkeys(article_numbers):
            parts = [
                c
                for c in self._by_article.get(number, [])
                if law_ids is None or c.metadata.law_id in law_ids
            ]
            found += sorted(
                parts,
                key=lambda c: (c.metadata.law_id, c.metadata.language is not Language.AR, c.part),
            )
        return found

    def _score(self, found: Candidates, chunk_ids: list[str]) -> dict[str, float]:
        """Rerank scores, each the best against the query and its rewrites.

        An LLM rewrite's candidates (already fused from every query) are scored against
        fewer queries with ``RERANK_QUERY=rewrites`` (its MSA and French rewrites) or
        ``msa`` (the MSA rewrite only); ``all`` adds the question as typed.
        """
        if not chunk_ids:
            return {}
        texts = [self.chunks[cid].embed_text for cid in chunk_ids]
        queries = self.rerank_queries(found)
        scores = self._reranker.score(queries[0], texts)
        for query in queries[1:]:
            other = self._reranker.score(query, texts)
            scores = [max(a, b) for a, b in zip(scores, other, strict=True)]
        return dict(zip(chunk_ids, scores, strict=True))

    def rerank_queries(self, found: Candidates) -> list[str]:
        """The queries the reranker scores ``found`` against (``RERANK_QUERY``)."""
        mode = self.settings.rerank_query
        if mode == "all" or "llm" not in found.rewrite_kinds or not found.rewritten:
            return found.queries
        if mode == "msa":
            return [found.rewritten]
        return found.queries[1:]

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
        return self.rerank(self.candidates(query), top_k=top_k, rerank_candidates=rerank_candidates)

    def candidates(self, query: str) -> Candidates:
        """The stages before reranking: lookup, BM25, dense and fusion.

        They do not depend on the reranker, so an evaluation can compute them once and
        rerank them with several reranker settings (see :mod:`~.cache`).
        """
        timings: dict[str, float] = {}
        script = detect_script(query)
        with _timer(timings, "lookup"):
            refs = [r.number for r in find_article_refs(query)]
        rankings: dict[str, list[str]] = {}
        if self.settings.parallel_retrieval and self.rewriter is not None:
            # The question as typed is searched while the rewrite (an LLM call) is on its
            # way; "rewrite" is then only the time spent waiting for it afterwards.
            darija = analyze(query, self.lexicon)
            languages = bm25_languages("mixed" if darija.is_arabizi else script)
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(self.rewriter.rewrite, query, darija)
                self._search_queries([query], 0, languages, rankings, timings)
                with _timer(timings, "rewrite"):
                    rewrite = pending.result()
            rewrites = rewrite.queries if rewrite else []
            self._search_queries(rewrites, 1, languages, rankings, timings)
        else:
            with _timer(timings, "rewrite"):  # the LLM call, when there is one
                darija, rewrite = self.rewrite(query)
            # Arabizi is Latin script but Darija: its MSA rewrite needs the Arabic index, and
            # its French words the French one, so both are searched for the query and rewrite.
            languages = bm25_languages("mixed" if darija.is_arabizi else script)
            queries = [query] + (rewrite.queries if rewrite else [])
            self._search_queries(queries, 0, languages, rankings, timings)
        # The same order whichever way they were searched: BM25 per query, then dense.
        rankings = {
            name: rankings[name]
            for name in sorted(rankings, key=lambda n: (n.startswith("dense"), _query_index(n)))
        }

        with _timer(timings, "fusion"):
            fused = rrf_scores(list(rankings.values()), self.settings.rrf_k)
        timings = {stage: timings[stage] for stage in STAGES if stage in timings}
        return Candidates(
            query=query,
            script=script,
            article_refs=refs,
            bm25_languages=[lang.value for lang in languages],
            rankings=rankings,
            fused=fused,
            darija=darija,
            timings_ms=timings,
            rewritten=rewrite.text if rewrite else None,
            rewrite_kinds=list(rewrite.kinds) if rewrite else [],
            rewrite_queries=rewrite.queries if rewrite else [],
            rewrite_fr=rewrite.french if rewrite else None,
        )

    def _search_queries(
        self,
        queries: list[str],
        first: int,
        languages: list[Language],
        rankings: dict[str, list[str]],
        timings: dict[str, float],
    ) -> None:
        """BM25 and dense rankings of ``queries`` (the ``first``-th query on), into ``rankings``."""
        top_n = self.settings.retrieve_top_n
        with _timer(timings, "bm25"):
            for index, text in enumerate(queries, start=first):
                suffix = _suffix(index)
                for language in languages:
                    tokens = tokens_for(
                        language,
                        text,
                        ar_prefixes=self.settings.bm25_ar_prefixes,
                        fr_analyzer=self.settings.bm25_fr_analyzer,
                    )
                    found = self._bm25[language].search(tokens, top_n)
                    rankings[f"bm25_{language.value}{suffix}"] = [cid for cid, _ in found]
        if not queries:
            return
        with _timer(timings, "embed"):
            vectors = self.encode(queries)
        with _timer(timings, "dense"):
            for index, vector in enumerate(vectors, start=first):
                points = self.client.query_points(
                    COLLECTION, query=vector.tolist(), limit=top_n
                ).points
                name = f"dense{_suffix(index)}"
                rankings[name] = [str((p.payload or {})["chunk_id"]) for p in points]

    def retrievers_agree(self, rankings: Mapping[str, list[str]]) -> bool:
        """Whether BM25 and dense give the question as typed the same top chunks.

        The top ``RERANK_AGREE_TOP`` of the dense ranking and of one BM25 ranking (either
        language) hold the same chunks, in any order.
        """
        top = self.settings.rerank_agree_top
        dense = rankings.get("dense", [])[:top]
        if len(dense) < top:
            return False
        return any(
            set(rankings[name][:top]) == set(dense)
            for name in rankings
            if name.startswith("bm25") and _query_index(name) == 0
        )

    def rerank(
        self,
        found: Candidates,
        *,
        top_k: int | None = None,
        rerank_candidates: int | None = None,
    ) -> SearchResult:
        """Rerank the fused candidates and build the result."""
        top_k = top_k or self.settings.top_k
        rerank_candidates = rerank_candidates or self.settings.rerank_candidates
        top_n = self.settings.retrieve_top_n
        timings = dict(found.timings_ms)
        rankings, fused, darija = found.rankings, found.fused, found.darija
        # A law named in the query ("code de la famille", "09-08") restricts the lookup and
        # the candidates to it.
        named = self.law_aliases.named(found.query) if self.law_aliases else []
        looked_up = self.lookup(found.article_refs, set(named) if named else None)
        ambiguous = {
            number: laws
            for number in found.article_refs
            if len(
                laws := sorted(
                    {c.metadata.law_id for c in looked_up if c.metadata.article_number == number}
                )
            )
            > 1
        }
        topical = (
            self.law_aliases.by_topic(
                found.query, {law for laws in ambiguous.values() for law in laws}
            )
            if ambiguous and self.law_aliases
            else []
        )
        if len(topical) == 1:
            # "Article 14 : الطلاق ?": the topic words name the law, no need to ask.
            looked_up = [c for c in looked_up if c.metadata.law_id == topical[0]]
            ambiguous = {}
        if ambiguous and is_bare_article_query(found.query, find_article_refs(found.query)):
            # "Article 14 ?" and several laws have an article 14: ask which law.
            return SearchResult(
                query=found.query,
                script=found.script,
                article_refs=found.article_refs,
                bm25_languages=found.bm25_languages,
                hits=[],
                timings_ms=timings,
                darija=darija,
                named_laws=named,
                ambiguous_articles=ambiguous,
            )
        ordered = sorted(fused, key=lambda cid: (-fused[cid], cid))
        if named:
            ordered = [cid for cid in ordered if self.chunks[cid].metadata.law_id in named]
        lookup_ids = [c.chunk_id for c in looked_up]
        candidates = [cid for cid in ordered if cid not in set(lookup_ids)]
        candidates = candidates[:rerank_candidates]
        # Each retriever's own best chunks also reach the reranker: RRF can bury a chunk that
        # only one retriever found (dense rank 1, fused rank 22).
        extra = self.settings.rerank_pool_extra
        if extra:
            allowed = set(ordered) - set(lookup_ids)
            for name, ranking in rankings.items():
                if name == "fused":
                    continue
                for cid in [c for c in ranking if c in allowed][:extra]:
                    if cid not in candidates:
                        candidates.append(cid)

        if self.settings.rerank_pool_max:
            candidates = candidates[: self.settings.rerank_pool_max]
        agree = self.settings.rerank_candidates_agree
        if agree and self.retrievers_agree(rankings):
            candidates = candidates[:agree]

        score_of: dict[str, float] = {}
        with _timer(timings, "rerank"):
            # A named article answers the query: its chunks are returned without reranking,
            # unless several laws have it: then the reranker picks the law.
            if ambiguous:
                lookup_scores = self._score(found, lookup_ids)
                law_best: dict[str, float] = {}
                for cid, score in lookup_scores.items():
                    law = self.chunks[cid].metadata.law_id
                    law_best[law] = max(score, law_best.get(law, score))
                chosen = max(law_best, key=lambda law: (law_best[law], law))
                lookup_ids = [
                    cid for cid in lookup_ids if self.chunks[cid].metadata.law_id == chosen
                ]
                score_of = {cid: lookup_scores[cid] for cid in lookup_ids}
            elif not looked_up:
                score_of = self._score(found, candidates)

        bm25_ranks: dict[str, int] = {}
        for name, ranking in rankings.items():
            if name.startswith("bm25"):
                for rank, cid in enumerate(ranking, start=1):
                    bm25_ranks[cid] = min(rank, bm25_ranks.get(cid, rank))
        dense_ranks: dict[str, int] = {}
        for name in [n for n in rankings if n.startswith("dense")]:
            for rank, cid in enumerate(rankings[name], start=1):
                dense_ranks[cid] = min(rank, dense_ranks.get(cid, rank))

        def hit(cid: str, *, lookup: bool = False) -> Hit:
            return Hit(
                chunk=self.chunks[cid],
                score=score_of.get(cid),
                lookup=lookup,
                bm25_rank=bm25_ranks.get(cid),
                dense_rank=dense_ranks.get(cid),
                rrf=fused.get(cid, 0.0),
            )

        if looked_up:
            hits = [hit(cid, lookup=True) for cid in lookup_ids]
        else:
            best = sorted(candidates, key=lambda cid: (-score_of[cid], -fused[cid], cid))
            hits = [hit(cid) for cid in best[:top_k]]
        return SearchResult(
            query=found.query,
            script=found.script,
            article_refs=found.article_refs,
            bm25_languages=found.bm25_languages,
            hits=self._with_arabic_for_stale_french(hits, score_of),
            top_score=max(score_of.values(), default=None),
            timings_ms=timings,
            rankings={**rankings, "fused": ordered[:top_n]},
            darija=darija,
            candidate_scores=score_of,
            rewritten=found.rewritten,
            rewrite_kinds=list(found.rewrite_kinds),
            rewrite_queries=found.queries[1:],
            rewrite_fr=found.rewrite_fr,
            named_laws=named,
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
            f"top rerank score: {_fmt(result.top_score)}"
            + (
                " (reranking skipped: named article)"
                if result.article_refs and result.hits and result.hits[0].lookup
                else ""
            ),
            f"is_darija: {result.darija.is_darija}; is_arabizi: {result.darija.is_arabizi}"
            + (f"; markers: {', '.join(result.darija.markers)}" if result.darija.markers else "")
            + (
                f"; French words: {', '.join(result.darija.french_words)}"
                if result.darija.french_words
                else ""
            )
            + (f"; lexicon terms: {', '.join(result.darija.terms)}" if result.darija.terms else "")
            + (
                "; not rewritten as Darija (no reviewed lexicon term)"
                if result.darija.is_darija and not result.darija.rewritten
                else ""
            ),
            "rewritten query: "
            + (
                f"{result.rewritten} ({', '.join(result.rewrite_kinds)})"
                if result.rewritten
                else "none"
            ),
            *[f"also searched: {q}" for q in result.rewrite_queries[1:]],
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
    """Add the time spent in the block to ``timings[stage]``."""
    start = time.perf_counter()
    try:
        yield
    finally:
        timings[stage] = timings.get(stage, 0.0) + (time.perf_counter() - start) * 1000.0
