"""Shared fixtures. Every test runs in an isolated working directory and environment."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

_SETTINGS_ENV_VARS = (
    "LLM_PROVIDER",
    "GEMINI_API_KEY",
    "DATA_DIR",
    "QDRANT_PATH",
    "INDEX_DIR",
    "EMBEDDING_MODEL",
    "EMBEDDING_REVISION",
    "RERANKER_MODEL",
    "RERANKER_REVISION",
    "TOKEN_CAP",
    "BM25_AR_PREFIXES",
    "BM25_FR_ANALYZER",
    "RETRIEVE_TOP_N",
    "RRF_K",
    "RERANK_CANDIDATES",
    "RERANK_POOL_EXTRA",
    "TOP_K",
    "RERANK_MAX_TOKENS",
    "REFUSAL_THRESHOLD",
    "SCOPE_FILE",
    "SCOPE_CONFIDENT_SCORE",
    "QUERY_REWRITER",
    "REWRITE_CONDENSE",
    "LAWS_DIR",
    "LAW_ALIASES",
    "DARIJA_LEXICON",
    "TORCH_THREADS",
    "RERANKER_BACKEND",
    "API_PORT",
    "UI_PORT",
    "API_URL",
    "DEBUG_SEARCH",
    "RATE_LIMIT_PER_MINUTE",
    "MAX_QUESTION_CHARS",
    "TRUST_FORWARDED_FOR",
    "SEED",
    "LOG_LEVEL",
)


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Run each test in an empty temp dir with no project settings in the environment.

    This keeps a developer's real ``.env`` from leaking into test results.
    """
    for name in _SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    yield tmp_path


@pytest.fixture
def repo_root() -> Path:
    """Absolute path to the repository root."""
    return Path(__file__).resolve().parents[1]
