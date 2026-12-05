"""Incremental indexing, one law at a time (index/store.update_index), with fake models."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from qdrant_client import QdrantClient
from test_retrieval import data_dir  # noqa: F401  # the fixture chunks and fake index

from morocco_legal_rag.chunking.build import read_chunks
from morocco_legal_rag.index.models import HashEmbedder
from morocco_legal_rag.index.store import (
    COLLECTION,
    IndexManifest,
    LawsBm25,
    _law_filter,
    build_bm25,
    read_manifest,
    update_index,
)
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.integration

REPO = Path(__file__).resolve().parents[2]


class CountingEmbedder(HashEmbedder):
    def __init__(self) -> None:
        super().__init__()
        self.encoded = 0

    def encode(self, texts: list[str]) -> np.ndarray:
        self.encoded += len(texts)
        return super().encode(texts)


@pytest.fixture
def processed(tmp_path: Path, data_dir: Path) -> Path:  # noqa: F811 (pytest fixture)
    """Two laws: the Code du travail fixture chunks, and a copy of 20 of them as "loi-test"."""
    out = tmp_path / "processed"
    source = data_dir / "processed" / "code-du-travail" / "chunks.jsonl"
    (out / "code-du-travail").mkdir(parents=True)
    shutil.copy(source, out / "code-du-travail" / "chunks.jsonl")
    _write_test_law(out, read_chunks(source)[:20])
    return out


def _write_test_law(out: Path, chunks: list) -> None:  # type: ignore[type-arg]
    folder = out / "loi-test"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "chunks.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for c in chunks:
            copy = c.model_copy(
                update={
                    "chunk_id": c.chunk_id.replace("code-du-travail:", "loi-test:"),
                    "counterpart_ids": [],
                    "metadata": c.metadata.model_copy(update={"law_id": "loi-test"}),
                }
            )
            fh.write(copy.model_dump_json() + "\n")


def _update(processed: Path, tmp: Path, embedder: CountingEmbedder, **kw):  # type: ignore[no-untyped-def]
    return update_index(
        processed,
        embedder,
        index_dir=tmp / "index",
        qdrant_path=tmp / "qdrant",
        ar_prefixes=kw.pop("ar_prefixes", True),
        fr_analyzer=True,
        **kw,
    )


def _points(tmp: Path, law_id: str) -> int:
    client = QdrantClient(path=str(tmp / "qdrant"))
    try:
        return client.count(COLLECTION, count_filter=_law_filter(law_id), exact=True).count
    finally:
        client.close()


def test_only_changed_laws_are_re_embedded(processed: Path, tmp_path: Path) -> None:
    embedder = CountingEmbedder()
    manifest, done = _update(processed, tmp_path, embedder)
    total = sum(manifest.chunks.values())
    assert done.full and embedder.encoded == total
    assert set(manifest.laws) == {"code-du-travail", "loi-test"}

    embedder.encoded = 0
    _, done = _update(processed, tmp_path, embedder)
    assert done.unchanged == ["code-du-travail", "loi-test"] and embedder.encoded == 0

    labour = _points(tmp_path, "code-du-travail")
    chunks = read_chunks(processed / "loi-test" / "chunks.jsonl")
    _write_test_law(processed, [c.model_copy(update={"chunk_id": c.chunk_id}) for c in chunks][:12])
    manifest, done = _update(processed, tmp_path, embedder)
    assert done.embedded == ["loi-test"] and done.unchanged == ["code-du-travail"]
    assert embedder.encoded == 12
    assert _points(tmp_path, "loi-test") == 12
    assert _points(tmp_path, "code-du-travail") == labour  # untouched
    assert sum(manifest.laws["loi-test"]["chunks"].values()) == 12


def test_a_removed_law_is_deleted(processed: Path, tmp_path: Path) -> None:
    embedder = CountingEmbedder()
    _update(processed, tmp_path, embedder)
    shutil.rmtree(processed / "loi-test")
    embedder.encoded = 0
    manifest, done = _update(processed, tmp_path, embedder)
    assert done.removed == ["loi-test"] and embedder.encoded == 0
    assert _points(tmp_path, "loi-test") == 0
    assert not (tmp_path / "index" / "bm25" / "loi-test").exists()
    assert set(manifest.laws) == {"code-du-travail"}


def test_new_analyzers_rebuild_bm25_without_embedding(processed: Path, tmp_path: Path) -> None:
    embedder = CountingEmbedder()
    _update(processed, tmp_path, embedder)
    embedder.encoded = 0
    manifest, done = _update(processed, tmp_path, embedder, ar_prefixes=False)
    assert done.bm25_only == ["code-du-travail", "loi-test"] and embedder.encoded == 0
    assert manifest.bm25_ar_prefixes is False


def test_full_or_a_new_embedder_re_embeds_everything(processed: Path, tmp_path: Path) -> None:
    embedder = CountingEmbedder()
    _update(processed, tmp_path, embedder)
    embedder.encoded = 0
    _, done = _update(processed, tmp_path, embedder, full=True)
    assert done.full and embedder.encoded > 0


def test_phase_4_layout_is_converted_without_embedding(processed: Path, tmp_path: Path) -> None:
    embedder = CountingEmbedder()
    manifest, _ = _update(processed, tmp_path, embedder)
    index = tmp_path / "index"
    # Rewrite it as a format 1 index: one BM25 per language, one chunks.jsonl, format 1.
    chunks = [
        c for law in sorted(manifest.laws) for c in read_chunks(index / "chunks" / f"{law}.jsonl")
    ]
    shutil.rmtree(index / "bm25")
    shutil.rmtree(index / "chunks")
    build_bm25(chunks, index, ar_prefixes=True, fr_analyzer=True)
    with (index / "chunks.jsonl").open("w", encoding="utf-8") as fh:
        fh.write("".join(c.model_dump_json() + "\n" for c in chunks))
    old = {**manifest.__dict__, "format": 1, "laws": {}}
    (index / "index_manifest.json").write_text(json.dumps(old), encoding="utf-8")

    embedder.encoded = 0
    manifest, done = _update(processed, tmp_path, embedder)
    assert done.bm25_only == ["code-du-travail", "loi-test"] and embedder.encoded == 0
    assert read_manifest(index).format == 2
    assert not (index / "bm25_ar").exists() and not (index / "chunks.jsonl").exists()
    bm25 = LawsBm25.load(index, manifest.laws, Language.FR)
    assert len(bm25.laws) == 2
    assert isinstance(manifest, IndexManifest)
