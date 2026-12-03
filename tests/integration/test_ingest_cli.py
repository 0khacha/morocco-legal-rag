"""`mlrag ingest` end to end on the fixture PDFs, in a temporary data directory."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from morocco_legal_rag.cli import app
from morocco_legal_rag.ingest.pipeline import sha256_of
from morocco_legal_rag.schemas import Article, Chunk

pytestmark = pytest.mark.integration

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "code-du-travail"


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A data dir whose manifest points at the fixture PDFs, with matching checksums."""
    data = tmp_path / "data"
    raw = data / "raw" / "code-du-travail"
    raw.mkdir(parents=True)
    manifest = yaml.safe_load((REPO / "data" / "manifest.yaml").read_text(encoding="utf-8"))
    # The fixture PDFs are Code du travail pages: keep only its entries.
    manifest["documents"] = [d for d in manifest["documents"] if d["law_id"] == "code-du-travail"]
    for entry in manifest["documents"]:
        target = raw / f"{entry['language']}.pdf"
        shutil.copy(FIXTURES / f"{entry['language']}.pdf", target)
        entry["sha256"] = sha256_of(target)
    (data / "manifest.yaml").write_text(yaml.safe_dump(manifest, allow_unicode=True), "utf-8")
    monkeypatch.setenv("DATA_DIR", str(data))
    return data


def test_ingest_writes_reproducible_outputs(data_dir: Path) -> None:
    runner = CliRunner()
    first = runner.invoke(app, ["ingest"])
    assert first.exit_code == 0, first.output
    out = data_dir / "processed" / "code-du-travail"
    articles_jsonl = (out / "articles.jsonl").read_bytes()
    assert (out / "pages_ar.jsonl").is_file()
    assert (out / "pages_fr.jsonl").is_file()

    rows = [Article.model_validate_json(line) for line in articles_jsonl.splitlines()]
    by_number = {a.article_number: a for a in rows}
    assert by_number["1"].text_ar is not None
    assert by_number["1"].text_ar.startswith("تسري أحكام هذا القانون")
    page = json.loads((out / "pages_ar.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert set(page) == {
        "page",
        "lines",
        "markers",
        "footnotes",
        "ocr",
        "line_sizes",
        "line_extents",
        "width",
        "body_size",
    }
    assert len(page["line_sizes"]) == len(page["lines"]) == len(page["line_extents"])

    second = runner.invoke(app, ["ingest"])
    assert second.exit_code == 0, second.output
    assert (out / "articles.jsonl").read_bytes() == articles_jsonl  # same input, same bytes


def test_dry_run_preview_writes_only_the_preview(data_dir: Path, tmp_path: Path) -> None:
    preview = tmp_path / "check.md"
    result = CliRunner().invoke(
        app,
        [
            "ingest",
            "--law",
            "code-du-travail",
            "--dry-run",
            "--preview",
            "1,39",
            "--preview-out",
            str(preview),
        ],
    )
    assert result.exit_code == 0, result.output
    assert not (data_dir / "processed").exists()
    text = preview.read_text(encoding="utf-8")
    assert "## Article 1" in text
    assert "## Article 39" in text
    assert '<div dir="rtl" lang="ar">' in text
    assert "First code points: `U+062A U+0633 U+0631 U+064A" in text


def test_checksum_mismatch_stops_ingest(data_dir: Path) -> None:
    (data_dir / "raw" / "code-du-travail" / "fr.pdf").write_bytes(b"%PDF-1.5 tampered")
    result = CliRunner().invoke(app, ["ingest"])
    assert result.exit_code != 0
    assert "does not match the manifest" in str(result.exception)


def test_unknown_law_is_rejected(data_dir: Path) -> None:
    result = CliRunner().invoke(app, ["ingest", "--law", "nope"])
    assert result.exit_code == 1


def test_chunk_writes_chunks_report_and_preview(data_dir: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["ingest"]).exit_code == 0
    preview = tmp_path / "chunks.md"
    result = runner.invoke(
        app,
        [
            "chunk",
            "--no-tokens",
            "--law",
            "code-du-travail",
            "--preview",
            "39",
            "--preview-out",
            str(preview),
        ],
    )
    assert result.exit_code == 0, result.output
    out = data_dir / "processed" / "code-du-travail"
    chunks = [Chunk.model_validate_json(line) for line in (out / "chunks.jsonl").open("rb")]
    assert "code-du-travail:ar:art-39:p01" in {c.chunk_id for c in chunks}
    report = json.loads((out / "chunk_report.json").read_text(encoding="utf-8"))
    assert "256" in report["empty"]["fr"]  # the fixtures also cut other articles off
    assert set(report["word_histogram"]) == {"ar", "fr"}
    assert "### `code-du-travail:fr:art-39:p01`" in preview.read_text(encoding="utf-8")


def test_chunk_needs_ingest_first(data_dir: Path) -> None:
    result = CliRunner().invoke(app, ["chunk", "--no-tokens"])
    assert result.exit_code == 1
    assert "run `mlrag ingest` first" in result.output
