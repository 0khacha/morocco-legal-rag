"""A file cache of retrieval candidates (lookup, BM25, dense, fusion) for evaluation runs.

Candidates do not depend on the reranker, so the reranker comparisons (candidate counts,
fp32 vs ONNX, threads) compute them once. An entry is keyed by a hash of everything that
decides them: the query, its Darija rewrite (which depends on the lexicon), the index
manifest (chunk checksums, embedder, analyzers) and the retrieval settings.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from morocco_legal_rag.config import Settings
from morocco_legal_rag.index.store import MANIFEST
from morocco_legal_rag.retrieve.search import Candidates


def manifest_digest(settings: Settings) -> str:
    """SHA-256 of the index manifest."""
    return hashlib.sha256((settings.index_dir / MANIFEST).read_bytes()).hexdigest()


def cache_key(
    query: str, settings: Settings, rewritten: str | None, digest: str, *, arabizi: bool = False
) -> str:
    """The key of ``query``'s candidates (``rewritten``: the rewrite searched with it).

    ``arabizi``: the query is searched on both BM25 indexes although it is Latin script, so
    its candidates differ from the same query's French-only ones (keys of other queries are
    unchanged).
    """
    parts = [query, rewritten or "", digest, str(settings.retrieve_top_n), str(settings.rrf_k)]
    if arabizi:
        parts.append("bm25:ar+fr")
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def candidates_key(candidates: Candidates, settings: Settings, digest: str) -> str:
    """The key of candidates as they were searched (their own query and rewrites).

    Store under this key, not under one worked out before the search: a rewriter can give
    another rewrite at search time (an LLM rewrite that fell back to the lexicon), and its
    candidates must not be filed under the rewrite that was not searched.
    """
    rewrites = candidates.queries[1:]
    return cache_key(
        candidates.query,
        settings,
        "".join(rewrites) if rewrites else None,
        digest,
        arabizi=candidates.darija.is_arabizi,
    )


def cache_meta(settings: Settings) -> dict[str, object]:
    """What every entry of a cache was computed with.

    ``fused_depth`` is how deep each BM25 and dense ranking goes (``RETRIEVE_TOP_N``); the
    fused ranking is their union, so any rerank candidate count up to it can reuse the cache.
    """
    return {"format": 1, "fused_depth": settings.retrieve_top_n, "rrf_k": settings.rrf_k}


class CandidateCache:
    """JSON Lines file: a ``{"meta": {...}}`` line, then ``{"key": ..., "candidates": {...}}``.

    New entries are appended as they are computed.
    """

    def __init__(self, path: Path, meta: dict[str, object] | None = None) -> None:
        """Load ``path`` if it exists; ``meta`` is recorded when the file has none."""
        self.path = path
        self.meta = meta
        self._entries: dict[str, Candidates] = {}
        self._has_meta = False
        self.hits = 0
        self.misses = 0
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                if "meta" in record:
                    self._has_meta = True
                    self.meta = record["meta"]
                    continue
                self._entries[record["key"]] = Candidates.from_json(record["candidates"])

    def __contains__(self, key: str) -> bool:
        """Whether ``key`` is cached (does not count as a hit)."""
        return key in self._entries

    def get(self, key: str) -> Candidates | None:
        """The cached candidates, counting hits and misses."""
        found = self._entries.get(key)
        if found is None:
            self.misses += 1
        else:
            self.hits += 1
        return found

    def valid(self, key: str, settings: Settings, digest: str) -> bool:
        """Whether ``key`` holds candidates whose own search gives ``key``.

        An entry filed under another rewrite than the one searched (an LLM rewrite that fell
        back to the lexicon while the key was worked out with the LLM rewrite) is not valid.
        """
        found = self._entries.get(key)
        return found is not None and candidates_key(found, settings, digest) == key

    def lookup(self, key: str, settings: Settings, digest: str) -> Candidates | None:
        """Like :meth:`get`, but an entry that is not :meth:`valid` is a miss."""
        if not self.valid(key, settings, digest):
            self.misses += 1
            return None
        return self.get(key)

    def put(self, key: str, candidates: Candidates) -> None:
        """Store and append to the file at once, so an interrupted run keeps its work."""
        self._entries[key] = candidates
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.meta is not None and not self._has_meta:
            old = self.path.read_text(encoding="utf-8") if self.path.is_file() else ""
            header = json.dumps({"meta": self.meta}) + "\n"
            self.path.write_text(header + old, encoding="utf-8", newline="\n")
            self._has_meta = True
        record = {"key": key, "candidates": candidates.to_json()}
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
