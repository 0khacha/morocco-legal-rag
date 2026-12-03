"""Build, update, save and open the hybrid index, one law at a time.

Layout (all gitignored, built by ``mlrag index``):

* ``<qdrant_path>/``: local Qdrant, collection ``chunks``, one point per chunk. The point ID
  is a UUIDv5 of the chunk ID; the payload holds ``chunk_id``, language, law and article.
  A law is replaced by deleting its points (filtered by ``law_id``) and adding the new ones.
* ``<index_dir>/bm25/<law_id>/bm25_ar/``, ``bm25_fr/``: one bm25s index per law and language
  over the analysed ``embed_text``, with ``chunk_ids.json`` mapping rows to chunk IDs.
  Searches merge the laws' results by score.
* ``<index_dir>/chunks/<law_id>.jsonl``: the indexed chunks, loaded for lookup and display.
* ``<index_dir>/index_manifest.json``: what the index was built from (per law: chunk file
  checksum and counts; models, analyzer switches), checked before every search.

``mlrag index`` updates the index incrementally (:func:`update_index`): only laws whose
``chunks.jsonl`` changed are re-embedded, removed laws are deleted, and a change of the BM25
analyzers rebuilds the BM25 indexes only. Everything is re-embedded only when the embedder
changes (or with ``--full``). An index in the phase 4 layout (one BM25 index per language)
is converted without re-embedding.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import uuid
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import bm25s
import numpy as np

from morocco_legal_rag.chunking.build import read_chunks
from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.index.models import Embedder
from morocco_legal_rag.schemas import Chunk, Language

if TYPE_CHECKING:
    from qdrant_client import QdrantClient, models

logger = logging.getLogger(__name__)

COLLECTION = "chunks"
CHUNK_NAMESPACE = uuid.UUID("5b1f8a52-3d0e-4c39-9a57-1c2b8e4f6d10")
"""Namespace of the UUIDv5 point IDs; never change it, or every point ID changes."""

MANIFEST = "index_manifest.json"
FORMAT = 2  # 1: one BM25 index per language and one chunks.jsonl (phase 4); 2: per law


class IndexUnavailableError(RuntimeError):
    """The index is missing or does not match the current chunks or settings."""


def point_id(chunk_id: str) -> str:
    """The Qdrant point ID of a chunk: a stable UUIDv5 of its chunk ID."""
    return str(uuid.uuid5(CHUNK_NAMESPACE, chunk_id))


@dataclass
class IndexManifest:
    """What an index was built from."""

    built_at: str
    chunk_files: dict[str, str]  # law_id -> SHA-256 of its chunks.jsonl
    embedder: str
    dim: int
    bm25_ar_prefixes: bool
    bm25_fr_analyzer: bool
    chunks: dict[str, int] = field(default_factory=dict)  # language -> chunks, all laws
    fake: bool = False
    format: int = 1
    laws: dict[str, dict[str, Any]] = field(default_factory=dict)  # law_id -> counts, time


@dataclass
class IndexUpdate:
    """What :func:`update_index` did, per law."""

    embedded: list[str] = field(default_factory=list)
    bm25_only: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    full: bool = False


def chunk_files(processed_dir: Path) -> dict[str, str]:
    """SHA-256 of every ``<law_id>/chunks.jsonl`` under ``processed_dir``, by law."""
    return {
        path.parent.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(processed_dir.glob("*/chunks.jsonl"))
    }


def load_corpus(processed_dir: Path) -> list[Chunk]:
    """All chunks of all laws, in law then chunk order."""
    return [c for path in sorted(processed_dir.glob("*/chunks.jsonl")) for c in read_chunks(path)]


def _by_law(chunks: Iterable[Chunk]) -> dict[str, list[Chunk]]:
    laws: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        laws.setdefault(chunk.metadata.law_id, []).append(chunk)
    return dict(sorted(laws.items()))


def _check_kind(index_dir: Path, embedder: Embedder) -> IndexManifest | None:
    if not (index_dir / MANIFEST).is_file():
        return None
    existing = read_manifest(index_dir)
    if existing.fake != embedder.fake:
        kinds = {True: "fake", False: "real"}
        msg = (
            f"refusing to replace the {kinds[existing.fake]} index in {index_dir} with a "
            f"{kinds[embedder.fake]} one (fake indexes go to a separate '-fake' directory)"
        )
        raise IndexUnavailableError(msg)
    return existing


def build_index(
    chunks: list[Chunk],
    embedder: Embedder,
    *,
    index_dir: Path,
    qdrant_path: Path,
    files: dict[str, str],
    ar_prefixes: bool,
    fr_analyzer: bool,
    client: QdrantClient | None = None,
) -> IndexManifest:
    """Embed and index ``chunks``, replacing any previous index (a full rebuild).

    Args:
        chunks: Every chunk to index.
        embedder: Encodes ``embed_text``.
        index_dir: Where the BM25 indexes, chunk copies and manifest go.
        qdrant_path: Local Qdrant directory.
        files: Chunk file checksums (see :func:`chunk_files`), recorded in the manifest.
        ar_prefixes: Strip Arabic clitic prefixes for BM25.
        fr_analyzer: French BM25 analyzer (accents, elisions, stopwords).
        client: An open QdrantClient to use instead of opening ``qdrant_path``.

    Returns:
        The manifest written to ``index_dir``.
    """
    _check_kind(index_dir, embedder)
    if index_dir.exists():
        shutil.rmtree(index_dir)
    index_dir.mkdir(parents=True)
    owned = client is None
    if owned and qdrant_path.exists():
        # A fresh directory: in local mode a deleted collection's points can survive on
        # disk (seen on Windows) and come back in a re-created collection.
        shutil.rmtree(qdrant_path)
    laws = _by_law(chunks)
    manifest = _new_manifest(embedder, files, ar_prefixes, fr_analyzer)
    client = client or _open_client(qdrant_path)
    try:
        _recreate_collection(client, embedder.dim)
        for law_id, own in laws.items():
            _embed_law(client, embedder, law_id, own, delete_first=False)
            _write_law(index_dir, manifest, law_id, own, ar_prefixes, fr_analyzer)
    finally:
        if owned:
            client.close()
    return _save_manifest(index_dir, manifest)


def update_index(
    processed_dir: Path,
    embedder: Embedder,
    *,
    index_dir: Path,
    qdrant_path: Path,
    ar_prefixes: bool,
    fr_analyzer: bool,
    full: bool = False,
    client: QdrantClient | None = None,
) -> tuple[IndexManifest, IndexUpdate]:
    """Bring the index up to date with ``processed_dir``, one law at a time.

    Laws whose ``chunks.jsonl`` changed (or that are new) are re-embedded and their BM25
    indexes rebuilt; removed laws are deleted; unchanged laws are kept. A change of the BM25
    analyzers rebuilds every law's BM25 index, without embedding. A different embedder, or
    ``full``, rebuilds everything; so does a missing index.

    Returns:
        The new manifest, and what was done per law.
    """
    files = chunk_files(processed_dir)
    existing = _check_kind(index_dir, embedder)
    if (
        full
        or existing is None
        or existing.embedder != embedder.name
        or existing.dim != embedder.dim
    ):
        manifest = build_index(
            load_corpus(processed_dir),
            embedder,
            index_dir=index_dir,
            qdrant_path=qdrant_path,
            files=files,
            ar_prefixes=ar_prefixes,
            fr_analyzer=fr_analyzer,
            client=client,
        )
        return manifest, IndexUpdate(embedded=sorted(files), full=True)

    migrate = existing.format < FORMAT
    analyzers = (existing.bm25_ar_prefixes, existing.bm25_fr_analyzer) != (
        ar_prefixes,
        fr_analyzer,
    )
    changed = [law for law, sha in files.items() if existing.chunk_files.get(law) != sha]
    removed = [law for law in existing.chunk_files if law not in files]
    update = IndexUpdate(removed=removed)
    manifest = _new_manifest(embedder, files, ar_prefixes, fr_analyzer)
    manifest.laws = {k: v for k, v in existing.laws.items() if k in files and k not in changed}

    owned = client is None
    client = client or _open_client(qdrant_path)
    try:
        for law_id in removed:
            _delete_law(client, law_id)
            shutil.rmtree(index_dir / "bm25" / law_id, ignore_errors=True)
            (index_dir / "chunks" / f"{law_id}.jsonl").unlink(missing_ok=True)
        for law_id in files:
            own = read_chunks(processed_dir / law_id / "chunks.jsonl")
            if law_id in changed:
                _embed_law(client, embedder, law_id, own, delete_first=True)
                update.embedded.append(law_id)
            elif migrate or analyzers:
                update.bm25_only.append(law_id)
            else:
                update.unchanged.append(law_id)
                continue
            _write_law(index_dir, manifest, law_id, own, ar_prefixes, fr_analyzer)
    finally:
        if owned:
            client.close()
    if migrate:  # the phase 4 layout: one BM25 index per language, one chunks.jsonl
        for old in ("bm25_ar", "bm25_fr"):
            shutil.rmtree(index_dir / old, ignore_errors=True)
        (index_dir / "chunks.jsonl").unlink(missing_ok=True)
    return _save_manifest(index_dir, manifest), update


def _new_manifest(
    embedder: Embedder, files: dict[str, str], ar_prefixes: bool, fr_analyzer: bool
) -> IndexManifest:
    return IndexManifest(
        built_at=datetime.now(UTC).isoformat(timespec="seconds"),
        chunk_files=dict(files),
        embedder=embedder.name,
        dim=embedder.dim,
        bm25_ar_prefixes=ar_prefixes,
        bm25_fr_analyzer=fr_analyzer,
        fake=embedder.fake,
        format=FORMAT,
    )


def _open_client(qdrant_path: Path) -> QdrantClient:
    from qdrant_client import QdrantClient

    return QdrantClient(path=str(qdrant_path))


def _recreate_collection(client: QdrantClient, dim: int) -> None:
    from qdrant_client import models

    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    client.create_collection(
        COLLECTION, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE)
    )


def _law_filter(law_id: str) -> models.Filter:
    from qdrant_client import models

    return models.Filter(
        must=[models.FieldCondition(key="law_id", match=models.MatchValue(value=law_id))]
    )


def _delete_law(client: QdrantClient, law_id: str) -> None:
    from qdrant_client import models

    if client.collection_exists(COLLECTION):
        client.delete(COLLECTION, points_selector=models.FilterSelector(filter=_law_filter(law_id)))


def _embed_law(
    client: QdrantClient,
    embedder: Embedder,
    law_id: str,
    chunks: list[Chunk],
    *,
    delete_first: bool,
) -> None:
    """Replace the law's points in Qdrant with ``chunks``."""
    from qdrant_client import models

    if not client.collection_exists(COLLECTION):
        _recreate_collection(client, embedder.dim)
    elif delete_first:
        _delete_law(client, law_id)
    vectors = embedder.encode([c.embed_text for c in chunks]) if chunks else np.zeros((0, 1))
    points = [
        models.PointStruct(
            id=point_id(c.chunk_id),
            vector=vectors[i].tolist(),
            payload={
                "chunk_id": c.chunk_id,
                "language": c.metadata.language.value,
                "law_id": c.metadata.law_id,
                "article_number": c.metadata.article_number,
            },
        )
        for i, c in enumerate(chunks)
    ]
    for start in range(0, len(points), 256):
        client.upsert(COLLECTION, points[start : start + 256])
    logger.info("embedded %d chunks of %s with %s", len(chunks), law_id, embedder.name)


def _write_law(
    index_dir: Path,
    manifest: IndexManifest,
    law_id: str,
    chunks: list[Chunk],
    ar_prefixes: bool,
    fr_analyzer: bool,
) -> None:
    """The law's BM25 indexes and chunk copy, and its manifest entry."""
    folder = index_dir / "bm25" / law_id
    shutil.rmtree(folder, ignore_errors=True)
    counts = build_bm25(chunks, folder, ar_prefixes=ar_prefixes, fr_analyzer=fr_analyzer)
    (index_dir / "chunks").mkdir(parents=True, exist_ok=True)
    with (index_dir / "chunks" / f"{law_id}.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for chunk in chunks:
            fh.write(chunk.model_dump_json() + "\n")
    manifest.laws[law_id] = {
        "chunks": counts,
        "indexed_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def _save_manifest(index_dir: Path, manifest: IndexManifest) -> IndexManifest:
    manifest.laws = dict(sorted(manifest.laws.items()))
    totals: dict[str, int] = {lang.value: 0 for lang in Language}
    for entry in manifest.laws.values():
        for lang, count in entry["chunks"].items():
            totals[lang] = totals.get(lang, 0) + count
    manifest.chunks = totals
    index_dir.mkdir(parents=True, exist_ok=True)
    (index_dir / MANIFEST).write_text(
        json.dumps(asdict(manifest), indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    logger.info("index: %s chunks over %d laws", manifest.chunks, len(manifest.laws))
    return manifest


def build_bm25(
    chunks: list[Chunk], index_dir: Path, *, ar_prefixes: bool, fr_analyzer: bool
) -> dict[str, int]:
    """Write one BM25 index per language under ``index_dir``; return chunk counts."""
    counts = {}
    for language in Language:
        own = [c for c in chunks if c.metadata.language is language]
        counts[language.value] = len(own)
        corpus = [
            tokens_for(language, c.embed_text, ar_prefixes=ar_prefixes, fr_analyzer=fr_analyzer)
            for c in own
        ]
        target = index_dir / f"bm25_{language.value}"
        retriever = bm25s.BM25()
        if corpus:
            retriever.index(corpus, show_progress=False)
            retriever.save(str(target))
        else:
            target.mkdir(parents=True)
        (target / "chunk_ids.json").write_text(json.dumps([c.chunk_id for c in own]), "utf-8")
    return counts


def read_manifest(index_dir: Path) -> IndexManifest:
    """The manifest of an existing index.

    Raises:
        IndexUnavailableError: If there is no index in ``index_dir``.
    """
    path = index_dir / MANIFEST
    if not path.is_file():
        msg = f"no index in {index_dir}: run `mlrag index` first"
        raise IndexUnavailableError(msg)
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("fake", str(data.get("embedder", "")).startswith("hash-"))  # pre-phase-5
    return IndexManifest(**data)


def check_manifest(
    manifest: IndexManifest,
    *,
    files: dict[str, str],
    embedder: str,
    ar_prefixes: bool,
    fr_analyzer: bool,
    fake: bool = False,
) -> None:
    """Refuse a fake index for real models (and the reverse), or a stale index.

    Raises:
        IndexUnavailableError: Naming what differs, law by law.
    """
    if manifest.fake != fake:
        if manifest.fake:
            msg = "this index was built with fake models: refusing real queries (`mlrag index`)"
        else:
            msg = "this index was built with real models: refusing fake queries (use --fake)"
        raise IndexUnavailableError(msg)
    problems = []
    if manifest.format < FORMAT:
        problems.append("the index is in the phase 4 layout")
    new = sorted(set(files) - set(manifest.chunk_files))
    gone = sorted(set(manifest.chunk_files) - set(files))
    changed = sorted(
        law
        for law in files
        if law in manifest.chunk_files and files[law] != manifest.chunk_files[law]
    )
    if new:
        problems.append(f"not indexed yet: {', '.join(new)}")
    if gone:
        problems.append(f"no longer in the chunks: {', '.join(gone)}")
    if changed:
        problems.append(f"chunks changed since indexing: {', '.join(changed)}")
    if manifest.embedder != embedder:
        problems.append(f"built with {manifest.embedder}, searching with {embedder}")
    if (manifest.bm25_ar_prefixes, manifest.bm25_fr_analyzer) != (ar_prefixes, fr_analyzer):
        problems.append("the BM25 analyzer settings changed")
    if problems:
        msg = "index is stale (" + "; ".join(problems) + "): run `mlrag index`"
        raise IndexUnavailableError(msg)


def read_index_chunks(index_dir: Path) -> list[Chunk]:
    """The indexed chunks, in law then chunk order."""
    return [c for path in sorted((index_dir / "chunks").glob("*.jsonl")) for c in read_chunks(path)]


@dataclass
class Bm25Index:
    """One language's BM25 index (of one law)."""

    language: Language
    retriever: Any
    chunk_ids: list[str]

    @classmethod
    def load(cls, index_dir: Path, language: Language) -> Bm25Index:
        """Load the index of ``language`` from ``index_dir``."""
        folder = index_dir / f"bm25_{language.value}"
        ids = json.loads((folder / "chunk_ids.json").read_text(encoding="utf-8"))
        retriever = bm25s.BM25.load(str(folder)) if ids else None
        return cls(language, retriever, ids)

    def search(self, tokens: list[str], k: int) -> list[tuple[str, float]]:
        """Chunk IDs and scores, best first; only chunks sharing a token with the query."""
        if self.retriever is None or not tokens:
            return []
        k = min(k, len(self.chunk_ids))
        rows, scores = self.retriever.retrieve([tokens], k=k, show_progress=False)
        return [
            (self.chunk_ids[int(r)], float(s))
            for r, s in zip(rows[0], scores[0], strict=True)
            if s > 0
        ]


@dataclass
class LawsBm25:
    """One language's BM25 indexes over several laws, searched as one."""

    language: Language
    laws: list[Bm25Index]

    @classmethod
    def load(cls, index_dir: Path, law_ids: Iterable[str], language: Language) -> LawsBm25:
        """Every law's index of ``language`` under ``<index_dir>/bm25/``."""
        return cls(
            language, [Bm25Index.load(index_dir / "bm25" / law, language) for law in law_ids]
        )

    def search(self, tokens: list[str], k: int) -> list[tuple[str, float]]:
        """The best ``k`` over all laws, by score (each law scored on its own corpus)."""
        found = [hit for index in self.laws for hit in index.search(tokens, k)]
        found.sort(key=lambda hit: (-hit[1], hit[0]))
        return found[:k]
