"""Reading and validating ``data/manifest.yaml``."""

from __future__ import annotations

from pathlib import Path

import yaml

from morocco_legal_rag.schemas import Manifest


def load_manifest(path: Path) -> Manifest:
    """Load and validate the source manifest.

    Args:
        path: Path to the YAML manifest.

    Returns:
        The validated manifest. An empty file yields an empty manifest.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        pydantic.ValidationError: If the content does not match the schema.
    """
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Manifest.model_validate(raw)
