from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from morocco_legal_rag.config import Settings

pytestmark = pytest.mark.unit


def test_defaults_use_mock_llm_without_key() -> None:
    settings = Settings()
    assert settings.llm_provider == "auto" and settings.active_llm == "mock"
    assert settings.gemini_api_key is None
    assert settings.seed == 42


def test_derived_paths_are_built_with_pathlib() -> None:
    settings = Settings(data_dir=Path("corpus"))
    assert settings.raw_dir == Path("corpus") / "raw"
    assert settings.processed_dir == Path("corpus") / "processed"
    assert settings.manifest_path == Path("corpus") / "manifest.yaml"


def test_reads_dotenv_from_working_directory(isolated_env: Path) -> None:
    (isolated_env / ".env").write_text("SEED=7\nLOG_LEVEL=DEBUG\n", encoding="utf-8")
    settings = Settings()
    assert settings.seed == 7
    assert settings.log_level == "DEBUG"


def test_environment_overrides_dotenv(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (isolated_env / ".env").write_text("SEED=7\n", encoding="utf-8")
    monkeypatch.setenv("SEED", "9")
    assert Settings().seed == 9


def test_gemini_provider_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        Settings()


def test_api_key_is_not_exposed_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-value-for-test")
    settings = Settings()
    assert "dummy-value-for-test" not in repr(settings)
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "dummy-value-for-test"


def test_reranker_backend_defaults_to_int8_and_accepts_torch_for_fp32(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert Settings().reranker_backend == "onnx-int8"
    assert Settings(reranker_backend="fp32").reranker_backend == "fp32"
    monkeypatch.setenv("RERANKER_BACKEND", "torch")
    assert Settings().reranker_backend == "fp32"
    with pytest.raises(ValidationError):
        Settings(reranker_backend="int4")


def test_negative_seed_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(seed=-1)


def test_env_example_lists_every_setting(repo_root: Path) -> None:
    example = (repo_root / ".env.example").read_text(encoding="utf-8")
    keys = {line.split("=", 1)[0] for line in example.splitlines() if "=" in line}
    expected = {name.upper() for name in Settings.model_fields}
    assert expected <= keys


def test_space_mode_fills_only_the_settings_not_given() -> None:
    from morocco_legal_rag.config import SPACE_PRESET

    space = Settings(space_mode=True)
    assert {k: getattr(space, k) for k in SPACE_PRESET} == SPACE_PRESET
    assert Settings(space_mode=True, rerank_pool_extra=3).rerank_pool_extra == 3
    plain = Settings()
    assert (plain.rerank_query, plain.rerank_candidates, plain.rerank_pool_max) == (
        "rewrites",
        15,
        0,
    )


def test_space_mode_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPACE_MODE", "true")
    monkeypatch.setenv("RERANK_POOL_MAX", "18")
    settings = Settings()
    assert settings.space_mode and settings.rerank_pool_extra == 1
    assert settings.rerank_pool_max == 18  # the environment wins over the preset
