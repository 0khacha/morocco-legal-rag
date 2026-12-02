"""Command-line entry point: one sub-command per pipeline task.

Run with ``uv run python -m morocco_legal_rag.cli <command>`` or ``make <command>``.
"""

from __future__ import annotations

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
def ingest() -> None:
    """Extract and clean text from the files listed in the manifest."""
    _not_implemented(phase=2)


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
