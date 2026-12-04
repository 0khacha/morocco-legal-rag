from __future__ import annotations

import importlib
import importlib.util
import random
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from morocco_legal_rag import __version__
from morocco_legal_rag.cli import app
from morocco_legal_rag.utils.seed import set_seed

pytestmark = pytest.mark.unit


def test_set_seed_is_deterministic() -> None:
    set_seed(123)
    first = [random.random() for _ in range(5)]
    set_seed(123)
    assert [random.random() for _ in range(5)] == first


def test_set_seed_reports_python_random() -> None:
    assert set_seed(0)[0] == "random"


def test_set_seed_seeds_optional_libraries_when_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, int]] = []
    numpy = SimpleNamespace(random=SimpleNamespace(seed=lambda s: calls.append(("numpy", s))))
    torch = SimpleNamespace(
        manual_seed=lambda s: calls.append(("torch", s)),
        cuda=SimpleNamespace(
            is_available=lambda: True,
            manual_seed_all=lambda s: calls.append(("cuda", s)),
        ),
    )
    fakes: dict[str, Any] = {"numpy": numpy, "torch": torch}
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: fakes.get(name))
    monkeypatch.setattr(importlib, "import_module", lambda name: fakes[name])

    assert set_seed(7) == ["random", "numpy", "torch"]
    assert calls == [("numpy", 7), ("torch", 7), ("cuda", 7)]


def test_set_seed_rejects_negative() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        set_seed(-5)


def test_cli_version() -> None:
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_serve_runs_one_uvicorn_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: calls.append({"app": app, **kw}))
    result = CliRunner().invoke(app, ["serve", "--fake", "--host", "0.0.0.0", "--port", "7860"])
    assert result.exit_code == 0, result.output
    (call,) = calls
    assert (call["host"], call["port"], call["workers"]) == ("0.0.0.0", 7860, 1)
    assert call["app"].title == "Moroccan law RAG"


def test_the_cli_module_defines_everything_before_running() -> None:
    # `python -m morocco_legal_rag.cli` runs app() where the __main__ block sits: every
    # helper must be defined above it.
    import ast
    from pathlib import Path

    import morocco_legal_rag.cli as cli

    tree = ast.parse(Path(cli.__file__).read_text(encoding="utf-8"))
    main_blocks = [
        i
        for i, node in enumerate(tree.body)
        if isinstance(node, ast.If) and "__main__" in ast.dump(node)
    ]
    assert main_blocks == [len(tree.body) - 1]


def test_warmup_loads_the_models_once() -> None:
    result = CliRunner().invoke(app, ["warmup", "--fake"])
    assert result.exit_code == 0, result.output
    assert result.output.startswith("models ready in ")


def test_serve_and_ui_ports_default_to_api_port_and_ui_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    import uvicorn

    served: list[int] = []
    commands: list[tuple[list[str], dict[str, str]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: served.append(kw["port"]))
    monkeypatch.setattr(subprocess, "call", lambda cmd, env: commands.append((cmd, env)) or 0)

    assert CliRunner().invoke(app, ["serve", "--fake"]).exit_code == 0
    assert CliRunner().invoke(app, ["ui"]).exit_code == 0
    monkeypatch.setenv("API_PORT", "9001")
    monkeypatch.setenv("UI_PORT", "9002")
    assert CliRunner().invoke(app, ["serve", "--fake"]).exit_code == 0
    assert CliRunner().invoke(app, ["ui"]).exit_code == 0

    assert served == [8010, 9001]
    (default_cmd, default_env), (env_cmd, env_env) = commands
    assert default_cmd[default_cmd.index("--server.port") + 1] == "8510"
    assert default_env["API_URL"] == "http://127.0.0.1:8010"
    assert env_cmd[env_cmd.index("--server.port") + 1] == "9002"
    assert env_env["API_URL"] == "http://127.0.0.1:9001"
