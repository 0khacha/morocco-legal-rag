from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from morocco_legal_rag.manifest import load_manifest

pytestmark = pytest.mark.unit


def test_repository_manifest_is_valid(repo_root: Path) -> None:
    load_manifest(repo_root / "data" / "manifest.yaml")


def test_empty_file_gives_empty_manifest(isolated_env: Path) -> None:
    path = isolated_env / "manifest.yaml"
    path.write_text("", encoding="utf-8")
    assert load_manifest(path).documents == []


def test_invalid_manifest_raises(isolated_env: Path) -> None:
    path = isolated_env / "manifest.yaml"
    path.write_text("schema_version: 99\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        load_manifest(path)


def test_missing_file_raises(isolated_env: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_manifest(isolated_env / "absent.yaml")
