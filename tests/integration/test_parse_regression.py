"""The Code du travail must parse byte-identical across parser changes.

Compares a digest of the full ingest (every article's fields) and of the chunks (IDs and
text hashes, with the BGE-M3 tokenizer) with ``tests/fixtures/code-du-travail/parse_digest.yaml``,
written from the parser before the multi-law changes. Needs the full PDFs in
``data/raw/code-du-travail/`` (skipped otherwise); the chunk check also needs the ml extra
(marked slow).

Regenerate the baseline only for an intended change:
``uv run python tests/integration/test_parse_regression.py --write``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

from morocco_legal_rag.chunking.build import build_chunks
from morocco_legal_rag.config import Settings
from morocco_legal_rag.ingest.pipeline import ingest_law
from morocco_legal_rag.manifest import load_manifest
from morocco_legal_rag.schemas import Article

REPO = Path(__file__).resolve().parents[2]
LAW = "code-du-travail"
BASELINE = REPO / "tests" / "fixtures" / LAW / "parse_digest.yaml"
RAW = REPO / "data" / "raw"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (RAW / LAW / "ar.pdf").is_file() or not (RAW / LAW / "fr.pdf").is_file(),
        reason="the full Code du travail PDFs are not in data/raw/",
    ),
]


def _sha(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _articles() -> list[Article]:
    manifest = load_manifest(REPO / "data" / "manifest.yaml")
    entries = [d for d in manifest.documents if d.law_id == LAW]
    return ingest_law(LAW, entries, RAW).articles


def article_digest(articles: list[Article]) -> dict[str, object]:
    return {
        "articles": len(articles),
        "articles_sha256": _sha([a.model_dump_json() for a in articles]),
    }


def chunk_digest(articles: list[Article]) -> dict[str, object]:
    from morocco_legal_rag.index.models import token_counter

    settings = Settings()
    manifest = load_manifest(REPO / "data" / "manifest.yaml")
    entries = [d for d in manifest.documents if d.law_id == LAW]
    counter = token_counter(settings.embedding_model, settings.embedding_revision)
    chunks, _ = build_chunks(
        articles, entries, budget=250, token_counter=counter, token_cap=settings.token_cap
    )
    return {
        "chunks": len(chunks),
        "chunk_ids_sha256": _sha([c.chunk_id for c in chunks]),
        "text_hashes_sha256": _sha([f"{c.chunk_id} {c.text_sha256}" for c in chunks]),
    }


@pytest.fixture(scope="module")
def articles() -> list[Article]:
    return _articles()


@pytest.fixture(scope="module")
def baseline() -> dict[str, object]:
    data: dict[str, object] = yaml.safe_load(BASELINE.read_text(encoding="utf-8"))
    return data


def test_code_du_travail_articles_are_byte_identical(
    articles: list[Article], baseline: dict[str, object]
) -> None:
    digest = article_digest(articles)
    assert digest["articles"] == baseline["articles"] == 589
    assert digest["articles_sha256"] == baseline["articles_sha256"]


@pytest.mark.slow
@pytest.mark.skipif(
    importlib.util.find_spec("transformers") is None, reason="the ml extra is not installed"
)
def test_code_du_travail_chunks_are_byte_identical(
    articles: list[Article], baseline: dict[str, object]
) -> None:
    digest = chunk_digest(articles)
    for key in ("chunks", "chunk_ids_sha256", "text_hashes_sha256"):
        assert digest[key] == baseline[key], key


def test_code_du_travail_has_no_letter_split_from_its_word(articles: list[Article]) -> None:
    from morocco_legal_rag.ingest.checks import isolated_arabic_letters

    found = {a.article_number: isolated_arabic_letters(a.text_ar or "") for a in articles}
    assert {n: hits for n, hits in found.items() if hits} == {}


if __name__ == "__main__" and "--write" in sys.argv:
    parsed = _articles()
    values = {**article_digest(parsed), **chunk_digest(parsed)}
    lines = ["# Digest of the Code du travail parse (tests/integration/test_parse_regression.py)."]
    for key, value in values.items():
        pragma = "  # pragma: allowlist secret (digest of public text)" if "sha256" in key else ""
        lines.append(f"{key}: {json.dumps(value)}{pragma}")
    BASELINE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {BASELINE}")
