from __future__ import annotations

import uuid

import numpy as np
import pytest

from morocco_legal_rag.index.models import HashEmbedder, OverlapReranker
from morocco_legal_rag.index.store import (
    CHUNK_NAMESPACE,
    IndexManifest,
    IndexUnavailableError,
    check_manifest,
    point_id,
)
from morocco_legal_rag.retrieve.search import bm25_languages, rrf_scores
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit


def test_rrf_sums_reciprocal_ranks() -> None:
    scores = rrf_scores([["a", "b"], ["b", "c"]], k=60)
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["c"] == pytest.approx(1 / 62)
    assert max(scores, key=scores.__getitem__) == "b"


def test_rrf_of_nothing_is_empty() -> None:
    assert rrf_scores([[], []], k=60) == {}


@pytest.mark.parametrize(
    ("script", "languages"),
    [("ar", [Language.AR]), ("fr", [Language.FR]), ("mixed", [Language.AR, Language.FR])],
)
def test_bm25_routing(script: str, languages: list[Language]) -> None:
    assert bm25_languages(script) == languages  # type: ignore[arg-type]


def test_hash_embedder_is_deterministic_and_normalised() -> None:
    embedder = HashEmbedder(dim=64)
    first = embedder.encode(["عقد الشغل", "contrat de travail", ""])
    second = HashEmbedder(dim=64).encode(["عقد الشغل", "contrat de travail", ""])
    assert first.shape == (3, 64)
    assert np.array_equal(first, second)
    assert np.linalg.norm(first[0]) == pytest.approx(1.0)
    assert not first[2].any()  # no tokens, zero vector


def test_hash_embedder_puts_shared_words_closer() -> None:
    query, near, far = HashEmbedder().encode(
        ["durée du travail", "la durée normale du travail", "congé de maternité"]
    )
    assert float(query @ near) > float(query @ far)


def test_overlap_reranker_scores_share_of_query_tokens() -> None:
    scores = OverlapReranker().score("contrat travail", ["Le contrat de travail", "contrat", ""])
    assert scores == [1.0, 0.5, 0.0]
    assert OverlapReranker().score("", ["x"]) == [0.0]


def test_point_id_is_a_stable_uuid5() -> None:
    chunk = "code-du-travail:ar:art-39:p01"
    assert point_id(chunk) == str(uuid.uuid5(CHUNK_NAMESPACE, chunk))
    assert point_id(chunk) == point_id(chunk)
    assert point_id(chunk) != point_id("code-du-travail:fr:art-39:p01")


def _manifest() -> IndexManifest:
    return IndexManifest(
        built_at="2026-12-02T00:00:00+00:00",
        chunk_files={"code-du-travail": "a" * 64},
        embedder="hash-256",
        dim=256,
        bm25_ar_prefixes=True,
        bm25_fr_analyzer=True,
        format=2,
    )


def test_matching_manifest_is_accepted() -> None:
    check_manifest(
        _manifest(),
        files={"code-du-travail": "a" * 64},
        embedder="hash-256",
        ar_prefixes=True,
        fr_analyzer=True,
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            {"files": {"code-du-travail": "b" * 64}},
            "chunks changed since indexing: code-du-travail",
        ),
        (
            {"files": {"code-du-travail": "a" * 64, "loi-09-08": "c" * 64}},
            "not indexed yet: loi-09-08",
        ),
        ({"files": {}}, "no longer in the chunks: code-du-travail"),
        ({"embedder": "BAAI/bge-m3@x"}, "built with hash-256"),
        ({"ar_prefixes": False}, "analyzer settings changed"),
    ],
)
def test_stale_manifest_is_refused(change: dict[str, object], message: str) -> None:
    current: dict[str, object] = {
        "files": {"code-du-travail": "a" * 64},
        "embedder": "hash-256",
        "ar_prefixes": True,
        "fr_analyzer": True,
    }
    with pytest.raises(IndexUnavailableError, match=message):
        check_manifest(_manifest(), **{**current, **change})  # type: ignore[arg-type]


def test_an_index_in_the_phase_4_layout_is_refused() -> None:
    old = IndexManifest(**{**_manifest().__dict__, "format": 1})
    with pytest.raises(IndexUnavailableError, match="format 1 layout"):
        check_manifest(
            old,
            files={"code-du-travail": "a" * 64},
            embedder="hash-256",
            ar_prefixes=True,
            fr_analyzer=True,
        )
