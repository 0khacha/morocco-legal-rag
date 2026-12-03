"""Command-line entry point: one sub-command per pipeline task.

Run with ``uv run python -m morocco_legal_rag.cli <command>`` or ``make <command>``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from morocco_legal_rag import __version__
from morocco_legal_rag.config import Settings
from morocco_legal_rag.log import configure_logging
from morocco_legal_rag.utils.seed import set_seed

if TYPE_CHECKING:
    from morocco_legal_rag.index.models import Embedder, Reranker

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
    tokens: Annotated[
        bool,
        typer.Option(
            "--tokens/--no-tokens",
            help="Count BGE-M3 tokens: re-split chunks over TOKEN_CAP, report a histogram "
            "(needs the ml extra).",
        ),
    ] = True,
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

    counter = _token_counter(settings) if tokens else None
    for law_id in law_ids:
        out_dir = settings.processed_dir / law_id
        articles_path = out_dir / "articles.jsonl"
        if not articles_path.is_file():
            typer.echo(f"{articles_path} not found: run `mlrag ingest` first", err=True)
            raise typer.Exit(code=1)
        entries = [d for d in manifest.documents if d.law_id == law_id]
        chunks, report = build_chunks(
            read_articles(articles_path),
            entries,
            budget=budget,
            token_counter=counter,
            token_cap=settings.token_cap,
        )
        path = write_chunks(chunks, report, out_dir)
        split = {lang: len(nums) for lang, nums in report.split_articles.items()}
        typer.echo(f"{law_id}: {report.chunks} chunks (split articles: {split}) written to {path}")
        if counter is not None:
            typer.echo(
                f"{law_id}: tokens per embed_text {report.token_histogram}, "
                f"re-split for the {settings.token_cap}-token cap: {report.resplit_for_tokens}"
            )
        if preview is not None:
            numbers = [n.strip() for n in preview.split(",") if n.strip()]
            write_chunk_preview(chunks, numbers, preview_out)
            typer.echo(f"{law_id}: preview of {len(numbers)} articles written to {preview_out}")


def _token_counter(settings: Settings) -> Callable[[str], int] | None:
    from morocco_legal_rag.index.models import token_counter

    try:
        return token_counter(settings.embedding_model, settings.embedding_revision)
    except (ImportError, OSError) as error:  # pragma: no cover - no ml extra, or offline
        typer.echo(f"no tokenizer ({error}): word budget only, no token report", err=True)
        return None


def _models(settings: Settings, fake: bool) -> tuple[Embedder, Reranker]:
    """Load the embedder and reranker once for the whole command."""
    from morocco_legal_rag.index.models import (
        BgeM3Embedder,
        BgeReranker,
        HashEmbedder,
        OverlapReranker,
        set_torch_threads,
    )

    if fake:
        return HashEmbedder(), OverlapReranker()
    try:  # pragma: no cover - needs the ml extra and model downloads
        set_torch_threads(settings.torch_threads)
        return (
            BgeM3Embedder(
                settings.embedding_model,
                settings.embedding_revision,
                max_tokens=settings.token_cap,
            ),
            BgeReranker(
                settings.reranker_model,
                settings.reranker_revision,
                max_tokens=settings.rerank_max_tokens,
            ),
        )
    except ImportError as error:  # pragma: no cover
        typer.echo(f"{error}: install the ml extra (uv sync --extra ml) or pass --fake", err=True)
        raise typer.Exit(code=1) from error


def _release(*models: object) -> None:
    """Free the models' memory at the end of a command."""
    import gc

    for model in models:
        release = getattr(model, "release", None)
        if callable(release):
            release()
    gc.collect()


def _peak_ram() -> str:
    from morocco_legal_rag.utils.memory import peak_rss_mb

    peak = peak_rss_mb()
    return "peak RAM unknown" if peak is None else f"peak RAM {peak:,.0f} MiB"


FakeOption = Annotated[
    bool,
    typer.Option("--fake", help="Hash embedder and word-overlap reranker (tests, no download)."),
]


@app.command()
def index(fake: FakeOption = False) -> None:
    """Build the hybrid index (BM25 per language + dense in Qdrant) from every chunks.jsonl.

    With --fake the index goes to <INDEX_DIR>-fake and <QDRANT_PATH>-fake, never the real paths.
    """
    from morocco_legal_rag.index.store import (
        IndexUnavailableError,
        build_index,
        chunk_files,
        load_corpus,
    )

    settings = Settings().for_models(fake=fake)
    chunks = load_corpus(settings.processed_dir)
    if not chunks:
        typer.echo(f"no chunks under {settings.processed_dir}: run `mlrag chunk` first", err=True)
        raise typer.Exit(code=1)
    embedder, _ = _models(settings, fake)
    start = time.perf_counter()
    try:
        manifest = build_index(
            chunks,
            embedder,
            index_dir=settings.index_dir,
            qdrant_path=settings.qdrant_path,
            files=chunk_files(settings.processed_dir),
            ar_prefixes=settings.bm25_ar_prefixes,
            fr_analyzer=settings.bm25_fr_analyzer,
        )
    except IndexUnavailableError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    finally:
        _release(embedder)
    elapsed = time.perf_counter() - start
    typer.echo(
        f"indexed {manifest.chunks} chunks with {manifest.embedder} in {elapsed:.1f} s "
        f"into {settings.index_dir}"
    )


@app.command()
def search(
    query: Annotated[str, typer.Argument(help="The question, in French, Arabic or Darija.")],
    top_k: Annotated[int | None, typer.Option(min=1, help="Results (default TOP_K).")] = None,
    candidates: Annotated[
        int | None, typer.Option(min=1, help="Reranked candidates (default RERANK_CANDIDATES).")
    ] = None,
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Show ranks, scores and stage timings.")
    ] = False,
    fake: FakeOption = False,
) -> None:
    """Search the index and print the best chunks (for debugging retrieval)."""
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.search import Retriever, format_result

    settings = Settings().for_models(fake=fake)
    embedder, reranker = _models(settings, fake)
    try:
        retriever = Retriever.open(settings, embedder, reranker)
    except IndexUnavailableError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    try:
        result = retriever.search(query, top_k=top_k, rerank_candidates=candidates)
    finally:
        retriever.close()
        _release(embedder, reranker)
    typer.echo(format_result(result, verbose=verbose))


@app.command()
def smoke(
    queries: Annotated[Path, typer.Option(help="Smoke-set YAML.")] = Path("data/eval/smoke.yaml"),
    out: Annotated[Path, typer.Option(help="Markdown report.")] = Path("samples/phase5_smoke.md"),
    fake: FakeOption = False,
) -> None:
    """Run the retrieval smoke set, with and without the BM25 analyzers."""
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.smoke import load_smoke_set, run_smoke, write_smoke_report

    settings = Settings().for_models(fake=fake)
    embedder, reranker = _models(settings, fake)
    try:
        report = run_smoke(load_smoke_set(queries), settings, embedder, reranker)
    except IndexUnavailableError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    finally:
        _release(embedder, reranker)
    write_smoke_report(report, out)
    typer.echo(report.summary())
    typer.echo(f"report written to {out} and {out.with_suffix('.json')}; {_peak_ram()}")


@app.command()
def ask(
    question: Annotated[str, typer.Argument(help="The question, in French, Arabic or Darija.")],
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Show retrieval details and attempts.")
    ] = False,
    fault: Annotated[
        str | None,
        typer.Option(help="MockLLM fault mode, to see citation enforcement at work."),
    ] = None,
    out: Annotated[
        Path | None, typer.Option(help="Append the Markdown answer to this file.")
    ] = None,
    fake: FakeOption = False,
) -> None:
    """Answer a question from the indexed texts, with checked citations."""
    from morocco_legal_rag.generate.answer import Answerer, format_answer
    from morocco_legal_rag.generate.llm import FAULTS, MockLLM
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.search import Retriever

    settings = Settings().for_models(fake=fake)
    if settings.llm_provider != "mock":  # pragma: no cover - phase 9
        _not_implemented(phase=9)
    if fault is not None and fault not in FAULTS:
        typer.echo(f"--fault must be one of {', '.join(FAULTS)}", err=True)
        raise typer.Exit(code=1)
    embedder, reranker = _models(settings, fake)
    try:
        retriever = Retriever.open(settings, embedder, reranker)
    except IndexUnavailableError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    try:
        llm = MockLLM(fault=fault)
        answer = Answerer(settings, retriever, llm).ask(question)
    finally:
        retriever.close()
        _release(embedder, reranker)
    text = format_answer(answer, verbose=verbose)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(text + "\n---\n\n")
        typer.echo(f"answer appended to {out}")
    else:
        typer.echo(text)


@app.command()
def samples(
    questions: Annotated[Path, typer.Option(help="Samples YAML.")] = Path(
        "data/eval/phase5_samples.yaml"
    ),
    out: Annotated[Path, typer.Option(help="Markdown answers file (replaced).")] = Path(
        "samples/phase5_answers.md"
    ),
    smoke_queries: Annotated[Path, typer.Option(help="Smoke-set YAML.")] = Path(
        "data/eval/smoke.yaml"
    ),
    smoke_out: Annotated[
        Path | None,
        typer.Option(help="Also run the smoke set (same models, same process) to this report."),
    ] = None,
    fake: FakeOption = False,
) -> None:
    """Answer the sample questions (and optionally run the smoke set) loading the models once."""
    from morocco_legal_rag.generate.samples import load_samples, run_samples, write_samples
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.search import Retriever
    from morocco_legal_rag.retrieve.smoke import load_smoke_set, run_smoke, write_smoke_report

    settings = Settings().for_models(fake=fake)
    sample_list = load_samples(questions)
    embedder, reranker = _models(settings, fake)
    try:
        retriever = Retriever.open(settings, embedder, reranker)
    except IndexUnavailableError as error:
        _release(embedder, reranker)
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    try:
        report = None
        if smoke_out is not None:
            report = run_smoke(
                load_smoke_set(smoke_queries), settings, embedder, reranker, retriever=retriever
            )
        results = run_samples(sample_list, settings, retriever)
    finally:
        retriever.close()
        _release(embedder, reranker)
    peak = _peak_ram()
    intro = [
        f"Generated by `mlrag samples` from `{questions.as_posix()}`: embedder "
        f"`{embedder.name}`, reranker `{reranker.name}` ({settings.rerank_candidates} "
        f"candidates, {settings.rerank_max_tokens} tokens, {settings.torch_threads} torch "
        f"threads), MockLLM (extractive), refusal threshold {settings.refusal_threshold}.",
        "",
        f"Darija lexicon: {_lexicon_status(settings)}. Process {peak}.",
    ]
    write_samples(results, out, intro=intro)
    if report is not None and smoke_out is not None:
        write_smoke_report(report, smoke_out)
        typer.echo(report.summary())
        typer.echo(f"smoke report written to {smoke_out}")
    refused = sum(a.refused for _, a in results)
    typer.echo(f"{len(results)} answers ({refused} refusals) written to {out}; {peak}")


def _lexicon_status(settings: Settings) -> str:
    from morocco_legal_rag.lang.darija import Lexicon

    if not settings.darija_lexicon.is_file():
        return "missing"
    lexicon = Lexicon.load(settings.darija_lexicon)
    return f"{len(lexicon.reviewed)} of {len(lexicon.entries)} entries reviewed"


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
