from __future__ import annotations

import importlib
import importlib.util
import random
from types import SimpleNamespace
from typing import Any

import pytest
from typer.testing import CliRunner

from morocco_legal_rag import __version__
from morocco_legal_rag.cli import NOT_IMPLEMENTED_EXIT_CODE, app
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


@pytest.mark.parametrize("command", ["serve"])
def test_unimplemented_commands_fail_loudly(command: str) -> None:
    result = CliRunner().invoke(app, [command])
    assert result.exit_code == NOT_IMPLEMENTED_EXIT_CODE
    assert "Not implemented" in result.output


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
