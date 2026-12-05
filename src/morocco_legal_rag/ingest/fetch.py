"""Download the source files listed in the manifest into ``data/raw/`` (``mlrag fetch``).

Each entry's ``source_url`` is downloaded to ``data/raw/<file>`` and kept only if its SHA-256
matches the manifest. A file already present with the right checksum is skipped; one with a
different checksum is reported and left untouched (delete it to download it again).

Downloads are polite: one at a time, a pause between requests, a project User-Agent, and a
few retries with exponential backoff on network errors, timeouts, HTTP 429 and 5xx. Other
HTTP errors (404, 403) fail at once. The HTTP client is a plain function, so tests pass a fake.
"""

from __future__ import annotations

import hashlib
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from morocco_legal_rag import __version__
from morocco_legal_rag.schemas import TODO_VERIFY, ManifestEntry

log = logging.getLogger(__name__)

USER_AGENT = f"morocco-legal-rag/{__version__} (+https://github.com/0khacha/morocco-legal-rag)"
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class FetchError(Exception):
    """A download that failed; ``retryable`` says whether trying again may help."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        """Keep the message and whether a retry may help."""
        super().__init__(message)
        self.retryable = retryable


HttpGet = Callable[[str, float], bytes]
"""Fetch a URL with a timeout in seconds and return the body; raise FetchError on failure."""


def urllib_get(url: str, timeout: float) -> bytes:  # pragma: no cover - real network
    """Download ``url`` with urllib (no extra dependency)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body: bytes = response.read()
            return body
    except urllib.error.HTTPError as error:
        raise FetchError(f"HTTP {error.code}", retryable=error.code in RETRY_STATUSES) from error
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        reason = getattr(error, "reason", error)
        raise FetchError(f"network error: {reason}", retryable=True) from error


class Outcome(StrEnum):
    """What happened to one manifest entry."""

    DOWNLOADED = "downloaded"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True)
class FetchResult:
    """The outcome for one file, with the reason when it failed."""

    file: str
    outcome: Outcome
    detail: str = ""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(
    url: str,
    *,
    get: HttpGet,
    retries: int,
    backoff: float,
    timeout: float,
    sleep: Callable[[float], None],
) -> bytes:
    """The body of ``url``, retrying transient failures ``retries`` times with backoff."""
    attempt = 0
    while True:
        try:
            return get(url, timeout)
        except FetchError as error:
            if not error.retryable or attempt >= retries:
                raise
            wait = backoff * 2**attempt
            log.warning("%s: %s; retrying in %.0f s", url, error, wait)
            sleep(wait)
            attempt += 1


def fetch_sources(
    entries: Iterable[ManifestEntry],
    raw_dir: Path,
    *,
    get: HttpGet | None = None,
    retries: int = 3,
    backoff: float = 2.0,
    delay: float = 1.0,
    timeout: float = 60.0,
    sleep: Callable[[float], None] = time.sleep,
) -> list[FetchResult]:
    """Download every entry missing from ``raw_dir`` and check its SHA-256.

    Args:
        entries: Manifest entries (each with ``file``, ``source_url`` and ``sha256``).
        raw_dir: Directory the ``file`` paths are relative to (``data/raw``).
        get: The HTTP client (default :func:`urllib_get`).
        retries: Extra attempts after a transient failure.
        backoff: First wait before a retry, in seconds; doubled after each attempt.
        delay: Pause between two downloads, in seconds.
        timeout: Timeout of one request, in seconds.
        sleep: Waits (replaced in tests).

    Returns:
        One result per entry, in manifest order.
    """
    get = get or urllib_get
    results: list[FetchResult] = []
    downloaded_before = False
    for entry in entries:
        target = raw_dir / entry.file
        if target.is_file():
            actual = _sha256_file(target)
            if actual == entry.sha256:
                results.append(FetchResult(entry.file, Outcome.SKIPPED, "already present"))
            else:
                detail = "present with a different SHA-256; delete it to download it again"
                results.append(FetchResult(entry.file, Outcome.FAILED, detail))
            continue
        if entry.source_url == TODO_VERIFY:
            results.append(FetchResult(entry.file, Outcome.FAILED, "no verified source_url"))
            continue
        if downloaded_before:
            sleep(delay)
        downloaded_before = True
        url = str(entry.source_url)
        try:
            body = _download(
                url, get=get, retries=retries, backoff=backoff, timeout=timeout, sleep=sleep
            )
        except FetchError as error:
            results.append(FetchResult(entry.file, Outcome.FAILED, str(error)))
            continue
        actual = _sha256(body)
        if actual != entry.sha256:
            detail = f"SHA-256 {actual[:12]}… does not match the manifest ({entry.sha256[:12]}…)"
            results.append(FetchResult(entry.file, Outcome.FAILED, detail))
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        partial.write_bytes(body)
        partial.replace(target)
        log.info("downloaded %s (%d bytes)", target, len(body))
        results.append(FetchResult(entry.file, Outcome.DOWNLOADED, f"{len(body):,} bytes"))
    return results
