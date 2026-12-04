"""The index archive for the Docker build round-trips (no network)."""

from __future__ import annotations

import importlib.util
import sys
import tarfile
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.unit

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "space"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pack_then_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = tmp_path / "data"
    for part in ("index", "qdrant", "processed"):
        (data / part).mkdir(parents=True)
        (data / part / "file.txt").write_text(part, encoding="utf-8")
    (data / "qdrant" / ".lock").write_text("held", encoding="utf-8")
    archive = load("pack_data").pack(data, tmp_path / "dist")
    with tarfile.open(archive) as tar:
        assert not any(n.endswith(".lock") for n in tar.getnames())

    fetch = load("fetch_data")
    monkeypatch.setattr(fetch, "download", lambda repo: str(archive))
    monkeypatch.setattr(sys, "argv", ["fetch_data.py", "user/repo", str(tmp_path / "out")])
    fetch.main()
    assert (tmp_path / "out" / "qdrant" / "file.txt").read_text(encoding="utf-8") == "qdrant"
    assert (tmp_path / "out" / "processed" / "file.txt").exists()


def test_pack_needs_a_built_index(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="mlrag index"):
        load("pack_data").pack(tmp_path, tmp_path / "dist")
