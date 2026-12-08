"""Shared fixtures. Every test runs in an isolated working directory and environment."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from morocco_legal_rag.config import Settings

_SETTINGS_ENV_VARS = (
    *(name.upper() for name in Settings.model_fields),
    "SPACE_MODE",
)


def _no_network(*args: object, **kwargs: object) -> None:
    msg = "tests never call an LLM API: pass a fake post to the provider adapter"
    raise AssertionError(msg)


def _no_download(*args: object, **kwargs: object) -> bytes:
    msg = "tests never download sources: pass a fake get to fetch_sources"
    raise AssertionError(msg)


@pytest.fixture(scope="session", autouse=True)
def isolated_session(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """The same isolation for module- and session-scoped fixtures, set up before any test.

    Without it a module-scoped fixture (built before ``isolated_env``) reads the real
    ``.env`` from the repository folder, API keys included.
    """
    with pytest.MonkeyPatch.context() as patch:
        for name in _SETTINGS_ENV_VARS:
            patch.delenv(name, raising=False)
        patch.chdir(tmp_path_factory.mktemp("session-cwd"))
        patch.setattr("morocco_legal_rag.retrieve.llm_rewrite.http_post", _no_network)
        patch.setattr("morocco_legal_rag.generate.gemini.http_post", _no_network)
        patch.setattr("morocco_legal_rag.evaluation.judge.http_post", _no_network)
        patch.setattr("morocco_legal_rag.llm.chat.http_post", _no_network)
        patch.setattr("morocco_legal_rag.llm.gemini.http_post", _no_network)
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
    monkeypatch.setattr("morocco_legal_rag.llm.chat.http_post", _no_network)
    monkeypatch.setattr("morocco_legal_rag.llm.gemini.http_post", _no_network)
    monkeypatch.setattr("morocco_legal_rag.ingest.fetch.urllib_get", _no_download)
    yield tmp_path


@pytest.fixture
def repo_root() -> Path:
    """Absolute path to the repository root."""
    return Path(__file__).resolve().parents[1]
