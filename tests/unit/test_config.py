from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from morocco_legal_rag.config import Settings

pytestmark = pytest.mark.unit


def test_defaults_use_mock_llm_without_key() -> None:
    settings = Settings()
    assert settings.llm_provider is None and settings.active_llm == "mock"
    assert settings.llm_api_key is None and settings.answer_endpoint is None
    assert settings.active_rewriter == "mock" and settings.judge_endpoint is None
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
    monkeypatch.setenv("LLM_MODEL", "some-model")
    with pytest.raises(ValidationError, match="LLM_API_KEY"):
        Settings()


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"LLM_PROVIDER": "openai_compatible", "LLM_MODEL": "m"}, "LLM_BASE_URL"),
        ({"LLM_PROVIDER": "openai_compatible", "LLM_BASE_URL": "http://h/v1"}, "LLM_MODEL"),
        ({"QUERY_REWRITER": "llm"}, "rewriter model"),
        ({"JUDGE_PROVIDER": "openai_compatible", "JUDGE_MODEL": "j"}, "JUDGE_BASE_URL"),
    ],
)
def test_an_incomplete_provider_is_refused(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], message: str
) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=message):
        Settings()


def test_rewriter_and_judge_default_to_the_llm_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:8000/v1")
    monkeypatch.setenv("LLM_MODEL", "answer-model")
    monkeypatch.setenv("REWRITER_MODEL", "small-model")
    monkeypatch.setenv("JUDGE_PROVIDER", "gemini")
    monkeypatch.setenv("JUDGE_MODEL", "judge-model")
    monkeypatch.setenv("JUDGE_API_KEY", "judge-key")  # pragma: allowlist secret
    settings = Settings()
    assert settings.active_llm == "openai_compatible" and settings.active_rewriter == "llm"
    answer, rewriter, judge = (
        settings.answer_endpoint,
        settings.rewriter_endpoint,
        settings.judge_endpoint,
    )
    assert answer is not None and rewriter is not None and judge is not None
    assert answer.model == "answer-model" and answer.api_key is None  # a local server
    assert (rewriter.base_url, rewriter.model) == ("http://localhost:8000/v1", "small-model")
    # Another provider: nothing of the LLM_* provider is inherited.
    assert (judge.provider, judge.base_url, judge.model) == ("gemini", None, "judge-model")


def test_api_key_is_not_exposed_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_MODEL", "some-model")
    monkeypatch.setenv("LLM_API_KEY", "dummy-value-for-test")
    settings = Settings()
    assert "dummy-value-for-test" not in repr(settings)
    assert "dummy-value-for-test" not in repr(settings.answer_endpoint)
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == "dummy-value-for-test"


def test_former_names_still_work_with_a_deprecation_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from morocco_legal_rag import config

    config._warned.clear()
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-value-for-test")
    monkeypatch.setenv("GEMINI_ANSWER_TIMEOUT", "12")
    monkeypatch.setenv("QUERY_REWRITER", "gemini+lexicon")
    monkeypatch.setenv("JUDGE_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "dummy-judge-key")  # pragma: allowlist secret
    with pytest.warns(DeprecationWarning, match="GEMINI_API_KEY is deprecated: use LLM_API_KEY"):
        settings = Settings()
    answer, rewriter, judge = (
        settings.answer_endpoint,
        settings.rewriter_endpoint,
        settings.judge_endpoint,
    )
    assert answer is not None and rewriter is not None and judge is not None
    # The same models as before the provider settings.
    assert (answer.provider, answer.model, answer.timeout) == (
        "gemini",
        "gemini-3.5-flash-lite",
        12,
    )
    assert rewriter.model == "gemini-2.5-flash"
    assert rewriter.api_key == "dummy-value-for-test"  # pragma: allowlist secret
    assert settings.query_rewriter == "llm+lexicon"
    assert judge.provider == "openai_compatible"
    assert judge.api_key == "dummy-judge-key"  # pragma: allowlist secret
    assert judge.base_url == "https://api.groq.com/openai/v1"
    assert judge.extra_body == {"reasoning_effort": "medium", "include_reasoning": False}
    assert settings.judge_tpm == 8000
    assert all(getattr(settings, name) is None for name in config.LEGACY_FIELDS)


def test_a_new_name_wins_over_its_former_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_MODEL", "new-model")
    monkeypatch.setenv("GEMINI_ANSWER_MODEL", "old-model")
    monkeypatch.setenv("LLM_API_KEY", "dummy-value-for-test")
    endpoint = Settings().answer_endpoint
    assert endpoint is not None and endpoint.model == "new-model"
    monkeypatch.setenv("LLM_PROVIDER", "auto")  # former value: gemini with a key, else none
    monkeypatch.delenv("LLM_API_KEY")
    assert Settings().active_llm == "mock"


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
    from morocco_legal_rag.config import LEGACY_FIELDS

    expected = {name.upper() for name in Settings.model_fields if name not in LEGACY_FIELDS}
    assert expected <= keys
    assert not keys & {name.upper() for name in LEGACY_FIELDS}  # only current names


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
