"""Command-line entry point: one sub-command per pipeline task.

Run with ``uv run python -m morocco_legal_rag.cli <command>`` or ``make <command>``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from morocco_legal_rag import __version__
from morocco_legal_rag.config import Settings
from morocco_legal_rag.log import configure_logging
from morocco_legal_rag.utils.seed import set_seed

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)

NOT_IMPLEMENTED_EXIT_CODE = 2


@app.callback()
def _setup() -> None:
    """Load settings, configure logging and seed RNGs before every command."""
    settings = Settings()
    configure_logging(settings.log_level)
    set_seed(settings.seed)


def _not_implemented(phase: int) -> None:
    typer.echo(f"Not implemented yet (planned for phase {phase}).", err=True)
    raise typer.Exit(code=NOT_IMPLEMENTED_EXIT_CODE)


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def ingest(
    law: Annotated[
        str | None, typer.Option(help="Only this law_id (default: every law in the manifest).")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Parse but write nothing to data/processed/.")
    ] = False,
    preview: Annotated[
        str | None,
        typer.Option(help='Comma-separated article numbers to render, e.g. "1,6,16".'),
    ] = None,
    preview_out: Annotated[Path, typer.Option(help="Markdown file for --preview.")] = Path(
        "samples/phase2_check.md"
    ),
) -> None:
    """Extract, split into articles and align the files listed in the manifest."""
    from morocco_legal_rag.ingest.pipeline import ingest_law, write_outputs, write_preview
    from morocco_legal_rag.manifest import load_manifest

    settings = Settings()
    manifest = load_manifest(settings.manifest_path)
    law_ids = list(dict.fromkeys(d.law_id for d in manifest.documents))
    if law is not None:
        if law not in law_ids:
            typer.echo(f"law_id {law!r} is not in {settings.manifest_path}", err=True)
            raise typer.Exit(code=1)
        law_ids = [law]
    if preview is not None and len(law_ids) != 1:
        typer.echo("--preview needs a single law: pass --law", err=True)
        raise typer.Exit(code=1)

    for law_id in law_ids:
        entries = [d for d in manifest.documents if d.law_id == law_id]
        result = ingest_law(law_id, entries, settings.raw_dir)
        if not dry_run:
            out = write_outputs(result, settings.processed_dir)
            typer.echo(f"{law_id}: {len(result.articles)} articles written to {out}")
        if preview is not None:
            numbers = [n.strip() for n in preview.split(",") if n.strip()]
            write_preview(result.articles, numbers, preview_out)
            typer.echo(f"{law_id}: preview of {len(numbers)} articles written to {preview_out}")


@app.command()
def chunk(
    law: Annotated[
        str | None, typer.Option(help="Only this law_id (default: every ingested law).")
    ] = None,
    budget: Annotated[int, typer.Option(min=20, help="Maximum words per chunk.")] = 250,
    preview: Annotated[
        str | None,
        typer.Option(help='Comma-separated article numbers to render, e.g. "39,586".'),
    ] = None,
    preview_out: Annotated[Path, typer.Option(help="Markdown file for --preview.")] = Path(
        "samples/phase3_check.md"
    ),
) -> None:
    """Split ingested articles into chunks (chunks.jsonl + chunk_report.json)."""
    from morocco_legal_rag.chunking.build import (
        build_chunks,
        read_articles,
        write_chunk_preview,
        write_chunks,
    )
    from morocco_legal_rag.manifest import load_manifest

    settings = Settings()
    manifest = load_manifest(settings.manifest_path)
    law_ids = list(dict.fromkeys(d.law_id for d in manifest.documents))
    if law is not None:
        if law not in law_ids:
            typer.echo(f"law_id {law!r} is not in {settings.manifest_path}", err=True)
            raise typer.Exit(code=1)
        law_ids = [law]
    if preview is not None and len(law_ids) != 1:
        typer.echo("--preview needs a single law: pass --law", err=True)
        raise typer.Exit(code=1)

    for law_id in law_ids:
        out_dir = settings.processed_dir / law_id
        articles_path = out_dir / "articles.jsonl"
        if not articles_path.is_file():
            typer.echo(f"{articles_path} not found: run `mlrag ingest` first", err=True)
            raise typer.Exit(code=1)
        entries = [d for d in manifest.documents if d.law_id == law_id]
        chunks, report = build_chunks(read_articles(articles_path), entries, budget=budget)
        path = write_chunks(chunks, report, out_dir)
        split = {lang: len(nums) for lang, nums in report.split_articles.items()}
        typer.echo(f"{law_id}: {report.chunks} chunks (split articles: {split}) written to {path}")
        if preview is not None:
            numbers = [n.strip() for n in preview.split(",") if n.strip()]
            write_chunk_preview(chunks, numbers, preview_out)
            typer.echo(f"{law_id}: preview of {len(numbers)} articles written to {preview_out}")


@app.command()
def index() -> None:
    """Chunk processed texts and build the hybrid (BM25 + dense) index."""
    _not_implemented(phase=4)


@app.command("eval")
def evaluate() -> None:
    """Run the evaluation harness on the golden set."""
    _not_implemented(phase=6)


@app.command()
def serve() -> None:
    """Start the FastAPI server."""
    _not_implemented(phase=8)


if __name__ == "__main__":
    app()
