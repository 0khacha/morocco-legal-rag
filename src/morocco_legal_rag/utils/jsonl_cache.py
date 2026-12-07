"""A small key-value cache in a JSON Lines file, appended as values are added.

Each line is ``{"key": ..., <field>: value}``; a later line wins over an earlier one with the
same key. Used for LLM responses (query rewrites, generated answers), so that an evaluation
run twice gives the same outputs and makes no new API call.
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


def cache_key(*parts: str) -> str:
    """SHA-256 of the parts joined by a unit separator."""
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


class JsonlCache:
    """Values (JSON objects) by key, loaded from and appended to a JSON Lines file."""

    def __init__(self, path: Path | None, field: str) -> None:
        """Load ``path`` if it exists (None: in memory only); ``field`` names the value."""
        self.path = path
        self.field = field
        self._entries: dict[str, dict[str, Any]] = {}
        if path is not None and path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self._entries[row["key"]] = row[field]

    def get(self, key: str) -> dict[str, Any] | None:
        """The cached value, if any."""
        return self._entries.get(key)

    def put(self, key: str, value: dict[str, Any]) -> None:
        """Keep a value and append it to the file.

        A file that cannot be written (read-only volume, full disk) is logged and the value
        kept in memory: the caller must not fail for it.
        """
        self._entries[key] = value
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                row = {"key": key, self.field: value}
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError as error:
            log.warning(
                "%s cache not written (%s): kept in memory", self.field, type(error).__name__
            )

    def __len__(self) -> int:
        """Values held."""
        return len(self._entries)
