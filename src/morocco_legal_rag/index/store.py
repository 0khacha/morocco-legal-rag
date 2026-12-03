"""Build, save and open the hybrid index.

Layout (all gitignored, rebuilt by ``mlrag index``):

* ``<qdrant_path>/``: local Qdrant, collection ``chunks``, one point per chunk. The point ID
  is a UUIDv5 of the chunk ID; the payload holds ``chunk_id``, language, law and article.
* ``<index_dir>/bm25_ar/``, ``bm25_fr/``: one bm25s index per language over the analysed
  ``embed_text``, with ``chunk_ids.json`` mapping rows to chunk IDs.
* ``<index_dir>/chunks.jsonl``: the indexed chunks, loaded for lookup and display.
* ``<index_dir>/index_manifest.json``: what the index was built from (chunk file checksums,
  models, analyzer switches, counts), checked before every search.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import uuid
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
    from qdrant_client import QdrantClient

logger = logging.getLogger(__name__)

COLLECTION = "chunks"
CHUNK_NAMESPACE = uuid.UUID("5b1f8a52-3d0e-4c39-9a57-1c2b8e4f6d10")
"""Namespace of the UUIDv5 point IDs; never change it, or every point ID changes."""

MANIFEST = "index_manifest.json"


class IndexUnavailableError(RuntimeError):
    """The index is missing or does not match the current chunks or settings."""


def point_id(chunk_id: str) -> str:
    """The Qdrant point ID of a chunk: a stable UUIDv5 of its chunk ID."""
    return str(uuid.uuid5(CHUNK_NAMESPACE, chunk_id))


@dataclass
class IndexManifest:
    """What an index was built from."""

    built_at: str
    chunk_files: dict[str, str]
    embedder: str
    dim: int
    bm25_ar_prefixes: bool
    bm25_fr_analyzer: bool
    chunks: dict[str, int] = field(default_factory=dict)
    fake: bool = False


def chunk_files(processed_dir: Path) -> dict[str, str]:
    """SHA-256 of every ``<law_id>/chunks.jsonl`` under ``processed_dir``, by law."""
    return {
        path.parent.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(processed_dir.glob("*/chunks.jsonl"))
    }


def load_corpus(processed_dir: Path) -> list[Chunk]:
    """All chunks of all laws, in law then chunk order."""
    return [c for path in sorted(processed_dir.glob("*/chunks.jsonl")) for c in read_chunks(path)]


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
    """Embed and index ``chunks``, replacing any previous index.

    Args:
        chunks: Every chunk to index.
        embedder: Encodes ``embed_text``.
        index_dir: Where the BM25 indexes, chunk copy and manifest go.
        qdrant_path: Local Qdrant directory.
        files: Chunk file checksums (see :func:`chunk_files`), recorded in the manifest.
        ar_prefixes: Strip Arabic clitic prefixes for BM25.
        fr_analyzer: French BM25 analyzer (accents, elisions, stopwords).
        client: An open QdrantClient to use instead of opening ``qdrant_path``.

    Returns:
        The manifest written to ``index_dir``.
    """
    from qdrant_client import QdrantClient, models

    if (index_dir / MANIFEST).is_file():
        existing = read_manifest(index_dir)
        if existing.fake != embedder.fake:
            kinds = {True: "fake", False: "real"}
            msg = (
                f"refusing to replace the {kinds[existing.fake]} index in {index_dir} with a "
                f"{kinds[embedder.fake]} one (fake indexes go to a separate '-fake' directory)"
            )
            raise IndexUnavailableError(msg)
    if index_dir.exists():
        shutil.rmtree(index_dir)
    index_dir.mkdir(parents=True)
    manifest = IndexManifest(
        built_at=datetime.now(UTC).isoformat(timespec="seconds"),
        chunk_files=files,
        embedder=embedder.name,
        dim=embedder.dim,
        bm25_ar_prefixes=ar_prefixes,
        bm25_fr_analyzer=fr_analyzer,
        fake=embedder.fake,
    )

    manifest.chunks = build_bm25(
        chunks, index_dir, ar_prefixes=ar_prefixes, fr_analyzer=fr_analyzer
    )

    vectors = embedder.encode([c.embed_text for c in chunks]) if chunks else np.zeros((0, 1))
    owned = client is None
    if owned and qdrant_path.exists():
        # A fresh directory: in local mode a deleted collection's points can survive on
        # disk (seen on Windows) and come back in a re-created collection.
        shutil.rmtree(qdrant_path)
    client = client or QdrantClient(path=str(qdrant_path))
    try:
        if client.collection_exists(COLLECTION):
            client.delete_collection(COLLECTION)
        client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(size=embedder.dim, distance=models.Distance.COSINE),
        )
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
    finally:
        if owned:
            client.close()

    with (index_dir / "chunks.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for chunk in chunks:
            handle.write(chunk.model_dump_json() + "\n")
    (index_dir / MANIFEST).write_text(
        json.dumps(asdict(manifest), indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    logger.info("indexed %s chunks with %s", manifest.chunks, embedder.name)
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
        IndexUnavailableError: Naming what differs.
    """
    if manifest.fake != fake:
        if manifest.fake:
            msg = "this index was built with fake models: refusing real queries (`mlrag index`)"
        else:
            msg = "this index was built with real models: refusing fake queries (use --fake)"
        raise IndexUnavailableError(msg)
    problems = []
    if manifest.chunk_files != files:
        problems.append("the chunks changed since the index was built")
    if manifest.embedder != embedder:
        problems.append(f"built with {manifest.embedder}, searching with {embedder}")
    if (manifest.bm25_ar_prefixes, manifest.bm25_fr_analyzer) != (ar_prefixes, fr_analyzer):
        problems.append("the BM25 analyzer settings changed")
    if problems:
        msg = "index is stale (" + "; ".join(problems) + "): run `mlrag index`"
        raise IndexUnavailableError(msg)


@dataclass
class Bm25Index:
    """One language's BM25 index."""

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
