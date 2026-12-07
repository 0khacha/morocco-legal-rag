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
    "RERANK_QUERY",
    "RERANK_POOL_MAX",
    "SPACE_MODE",
    "ANSWER_CACHE_SIZE",
    "EMBEDDING_CACHE_SIZE",
    "TOP_K",
    "RERANK_MAX_TOKENS",
    "REFUSAL_THRESHOLD",
    "SCOPE_FILE",
    "SCOPE_CONFIDENT_SCORE",
    "QUERY_REWRITER",
    "REWRITE_CONDENSE",
    "GEMINI_MODEL",
    "GEMINI_TIMEOUT",
    "GEMINI_RATE_LIMIT_WAIT",
    "GEMINI_ANSWER_MODEL",
    "GEMINI_ANSWER_TIMEOUT",
    "GEMINI_ANSWER_THINKING_BUDGET",
    "GENERATION_CACHE",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "JUDGE_PROVIDER",
    "JUDGE_RPM",
    "JUDGE_TPM",
    "JUDGE_MODEL",
    "JUDGE_CACHE",
    "REWRITE_CACHE",
    "REWRITE_LLM_LONG_FRENCH",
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


def _no_network(*args: object, **kwargs: object) -> None:
    msg = "tests never call the Gemini API: pass a fake post to GeminiRewriter or GeminiLLM"
    raise AssertionError(msg)


def _no_download(*args: object, **kwargs: object) -> bytes:
    msg = "tests never download sources: pass a fake get to fetch_sources"
    raise AssertionError(msg)


@pytest.fixture(scope="session", autouse=True)
def isolated_session(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """The same isolation for module- and session-scoped fixtures, set up before any test.

    Without it a module-scoped fixture (built before ``isolated_env``) reads the real
    ``.env`` from the repository folder, Gemini key included.
    """
    with pytest.MonkeyPatch.context() as patch:
        for name in _SETTINGS_ENV_VARS:
            patch.delenv(name, raising=False)
        patch.chdir(tmp_path_factory.mktemp("session-cwd"))
        patch.setattr("morocco_legal_rag.retrieve.llm_rewrite.http_post", _no_network)
        patch.setattr("morocco_legal_rag.generate.gemini.http_post", _no_network)
        patch.setattr("morocco_legal_rag.evaluation.judge.http_post", _no_network)
        yield


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Run each test in an empty temp dir with no project settings in the environment.

    This keeps a developer's real ``.env`` from leaking into test results.
    """
    for name in _SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("morocco_legal_rag.retrieve.llm_rewrite.http_post", _no_network)
    monkeypatch.setattr("morocco_legal_rag.generate.gemini.http_post", _no_network)
    monkeypatch.setattr("morocco_legal_rag.evaluation.judge.http_post", _no_network)
    monkeypatch.setattr("morocco_legal_rag.ingest.fetch.urllib_get", _no_download)
    yield tmp_path


@pytest.fixture
def repo_root() -> Path:
    """Absolute path to the repository root."""
    return Path(__file__).resolve().parents[1]
