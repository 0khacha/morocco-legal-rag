"""Logging setup shared by the CLI, the API and the evaluation scripts."""

from __future__ import annotations

import logging

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def configure_logging(level: str = "INFO") -> None:
    """Configure the root logger once, with a single stderr handler.

    Args:
        level: A standard logging level name such as ``"INFO"``.
    """
    logging.basicConfig(level=level.upper(), format=_FORMAT, force=True)
