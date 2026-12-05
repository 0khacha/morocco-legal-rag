from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from morocco_legal_rag.cli import app
from morocco_legal_rag.ingest.fetch import FetchError, Outcome, fetch_sources
from morocco_legal_rag.schemas import TODO_VERIFY, ManifestEntry

pytestmark = pytest.mark.unit

# Synthetic URLs and bytes only: nothing here touches the network.
PDF_A = b"%PDF-1.7 law a"
PDF_B = b"%PDF-1.7 law b"
URL_A = "https://www.example.gov.ma/a.pdf"
URL_B = "https://www.example.gov.ma/b.pdf"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _entry(file: str, url: str, data: bytes, **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "law_id": file.split("/")[0],
        "title_fr": "Loi d'exemple",
        "law_number": TODO_VERIFY,
        "language": "fr",
        "file": file,
        "source_url": url,
        "downloaded_at": "2026-01-01",
        "publication_date": TODO_VERIFY,
        "bo_number": TODO_VERIFY,
        "status": "in_force",
        "consolidated": True,
        "sha256": _sha(data),
    }
    base.update(overrides)
    return base


def _entries(*raw: dict[str, Any]) -> list[ManifestEntry]:
    return [ManifestEntry.model_validate(r) for r in raw]


class FakeHttp:
    """Serves fixed bodies or errors per URL and records every call."""

    def __init__(self, responses: dict[str, list[bytes | FetchError]]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def __call__(self, url: str, timeout: float) -> bytes:
        self.calls.append(url)
        result = self.responses[url].pop(0)
        if isinstance(result, FetchError):
            raise result
        return result


class Sleeps(list[float]):
    def __call__(self, seconds: float) -> None:
        self.append(seconds)


def test_downloads_missing_files_and_checks_them(tmp_path: Path) -> None:
    http = FakeHttp({URL_A: [PDF_A], URL_B: [PDF_B]})
    sleeps = Sleeps()
    entries = _entries(_entry("a/fr.pdf", URL_A, PDF_A), _entry("b/ar.pdf", URL_B, PDF_B))

    results = fetch_sources(entries, tmp_path, get=http, sleep=sleeps, delay=1.5)

    assert [r.outcome for r in results] == [Outcome.DOWNLOADED, Outcome.DOWNLOADED]
    assert (tmp_path / "a" / "fr.pdf").read_bytes() == PDF_A
    assert (tmp_path / "b" / "ar.pdf").read_bytes() == PDF_B
    assert sleeps == [1.5]  # a pause between two downloads, none before the first
    assert not list(tmp_path.rglob("*.part"))


def test_skips_files_already_present_with_the_right_checksum(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "fr.pdf").write_bytes(PDF_A)
    http = FakeHttp({})

    results = fetch_sources(_entries(_entry("a/fr.pdf", URL_A, PDF_A)), tmp_path, get=http)

    assert results[0].outcome is Outcome.SKIPPED
    assert http.calls == []


def test_leaves_a_present_file_with_another_checksum_alone(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "fr.pdf").write_bytes(b"edited by hand")
    http = FakeHttp({})

    (result,) = fetch_sources(_entries(_entry("a/fr.pdf", URL_A, PDF_A)), tmp_path, get=http)

    assert result.outcome is Outcome.FAILED
    assert "different SHA-256" in result.detail
    assert (tmp_path / "a" / "fr.pdf").read_bytes() == b"edited by hand"
    assert http.calls == []


def test_rejects_a_download_whose_checksum_does_not_match(tmp_path: Path) -> None:
    http = FakeHttp({URL_A: [b"a different file"]})

    (result,) = fetch_sources(_entries(_entry("a/fr.pdf", URL_A, PDF_A)), tmp_path, get=http)

    assert result.outcome is Outcome.FAILED
    assert "does not match the manifest" in result.detail
    assert not (tmp_path / "a" / "fr.pdf").exists()


def test_retries_transient_errors_with_backoff(tmp_path: Path) -> None:
    flaky = [FetchError("HTTP 503", retryable=True), FetchError("timeout", retryable=True), PDF_A]
    http = FakeHttp({URL_A: list(flaky)})
    sleeps = Sleeps()

    (result,) = fetch_sources(
        _entries(_entry("a/fr.pdf", URL_A, PDF_A)), tmp_path, get=http, sleep=sleeps, backoff=2
    )

    assert result.outcome is Outcome.DOWNLOADED
    assert http.calls == [URL_A] * 3
    assert sleeps == [2, 4]


def test_gives_up_after_the_last_retry(tmp_path: Path) -> None:
    http = FakeHttp({URL_A: [FetchError("HTTP 503", retryable=True)] * 3})
    sleeps = Sleeps()

    (result,) = fetch_sources(
        _entries(_entry("a/fr.pdf", URL_A, PDF_A)), tmp_path, get=http, sleep=sleeps, retries=2
    )

    assert result.outcome is Outcome.FAILED
    assert result.detail == "HTTP 503"
    assert len(http.calls) == 3


def test_does_not_retry_a_permanent_error_and_goes_on(tmp_path: Path) -> None:
    http = FakeHttp({URL_A: [FetchError("HTTP 404", retryable=False)], URL_B: [PDF_B]})

    results = fetch_sources(
        _entries(_entry("a/fr.pdf", URL_A, PDF_A), _entry("b/ar.pdf", URL_B, PDF_B)),
        tmp_path,
        get=http,
        sleep=Sleeps(),
    )

    assert [(r.outcome, r.detail) for r in results[:1]] == [(Outcome.FAILED, "HTTP 404")]
    assert results[1].outcome is Outcome.DOWNLOADED
    assert http.calls == [URL_A, URL_B]


def test_an_unverified_source_url_is_reported(tmp_path: Path) -> None:
    http = FakeHttp({})

    (result,) = fetch_sources(_entries(_entry("a/fr.pdf", TODO_VERIFY, PDF_A)), tmp_path, get=http)

    assert result.outcome is Outcome.FAILED
    assert "source_url" in result.detail
    assert http.calls == []


def _write_manifest(root: Path, *entries: dict[str, Any]) -> None:
    (root / "data").mkdir()
    manifest = {"schema_version": 1, "documents": list(entries)}
    (root / "data" / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")


def test_cli_fetch_reports_and_fails_on_errors(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_manifest(
        isolated_env, _entry("a/fr.pdf", URL_A, PDF_A), _entry("b/ar.pdf", URL_B, PDF_B)
    )
    http = FakeHttp({URL_A: [PDF_A], URL_B: [FetchError("HTTP 404", retryable=False)]})
    monkeypatch.setattr("morocco_legal_rag.ingest.fetch.urllib_get", http)
    monkeypatch.setattr("morocco_legal_rag.ingest.fetch.time.sleep", Sleeps())

    result = CliRunner().invoke(app, ["fetch"])

    assert result.exit_code == 1
    assert "downloaded a/fr.pdf" in result.output
    assert "failed     b/ar.pdf  HTTP 404" in result.output
    assert "1 downloaded, 0 skipped, 1 failed" in result.output
    assert (isolated_env / "data" / "raw" / "a" / "fr.pdf").read_bytes() == PDF_A


def test_cli_fetch_only_one_law(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_manifest(
        isolated_env, _entry("a/fr.pdf", URL_A, PDF_A), _entry("b/ar.pdf", URL_B, PDF_B)
    )
    http = FakeHttp({URL_B: [PDF_B]})
    monkeypatch.setattr("morocco_legal_rag.ingest.fetch.urllib_get", http)

    result = CliRunner().invoke(app, ["fetch", "--law", "b"])

    assert result.exit_code == 0, result.output
    assert http.calls == [URL_B]
    assert "1 downloaded, 0 skipped, 0 failed" in result.output


def test_cli_fetch_unknown_law(isolated_env: Path) -> None:
    _write_manifest(isolated_env, _entry("a/fr.pdf", URL_A, PDF_A))

    result = CliRunner().invoke(app, ["fetch", "--law", "nope"])

    assert result.exit_code == 1
