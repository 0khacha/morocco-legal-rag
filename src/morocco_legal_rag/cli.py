"""Command-line entry point: one sub-command per pipeline task.

Run `uv run mlrag <command> --help` for the options of each command.
"""

from __future__ import annotations

import json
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
    from morocco_legal_rag.evaluation.golden import GoldenEntry
    from morocco_legal_rag.index.models import Embedder, Reranker
    from morocco_legal_rag.lang.darija import Lexicon
    from morocco_legal_rag.retrieve.cache import CandidateCache
    from morocco_legal_rag.retrieve.rewrite import QueryRewriter

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)

EVAL_RATE_LIMIT_WAIT = 60.0
"""Seconds an evaluation keeps retrying a rate-limited LLM call before falling back: a
fallback would score the lexicon (or the extractive answer), not the configured model."""

REWRITERS = ("auto", "mock", "llm", "llm+lexicon", "off")


def _rewriter_option(value: str | None) -> str | None:
    """``--rewriter`` with the former ``gemini`` names read as ``llm``."""
    if value is not None and value.startswith("gemini"):
        current = value.replace("gemini", "llm", 1)
        typer.echo(f"--rewriter {value} is deprecated: use {current}", err=True)
        return current
    return value


@app.callback()
def _setup() -> None:
    """Load settings, configure logging and seed RNGs before every command."""
    settings = Settings()
    configure_logging(settings.log_level)
    set_seed(settings.seed)


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def fetch(
    law: Annotated[
        str | None, typer.Option(help="Only this law_id (default: every law in the manifest).")
    ] = None,
) -> None:
    """Download the source PDFs listed in the manifest into data/raw/ and check their SHA-256."""
    from morocco_legal_rag.ingest.fetch import Outcome, fetch_sources
    from morocco_legal_rag.manifest import load_manifest

    settings = Settings()
    manifest = load_manifest(settings.manifest_path)
    entries = [d for d in manifest.documents if law is None or d.law_id == law]
    if not entries:
        typer.echo(f"law_id {law!r} is not in {settings.manifest_path}", err=True)
        raise typer.Exit(code=1)
    results = fetch_sources(entries, settings.raw_dir)
    for result in results:
        typer.echo(f"{result.outcome:<10} {result.file}  {result.detail}")
    counts = {o: sum(r.outcome is o for r in results) for o in Outcome}
    typer.echo(", ".join(f"{n} {o}" for o, n in counts.items()))
    if counts[Outcome.FAILED]:
        typer.echo("Some files are missing: `mlrag ingest` needs every one of them.", err=True)
        raise typer.Exit(code=1)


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
        "samples/ingest_preview.md"
    ),
) -> None:
    """Extract, split into articles and align the files listed in the manifest."""
    from morocco_legal_rag.ingest.pipeline import ingest_law, write_outputs, write_preview
    from morocco_legal_rag.ingest.profile import load_profile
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
        profile = load_profile(settings.laws_dir, law_id)
        result = ingest_law(law_id, entries, settings.raw_dir, profile)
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
        "samples/chunk_preview.md"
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


def _embedder(settings: Settings, fake: bool) -> Embedder:
    """Load the embedding model (or its fake)."""
    from morocco_legal_rag.index.models import BgeM3Embedder, HashEmbedder, set_torch_threads

    if fake:
        return HashEmbedder()
    try:  # pragma: no cover - needs the ml extra and model downloads
        set_torch_threads(settings.torch_threads)
        return BgeM3Embedder(
            settings.embedding_model, settings.embedding_revision, max_tokens=settings.token_cap
        )
    except ImportError as error:  # pragma: no cover
        typer.echo(f"{error}: install the ml extra (uv sync --extra ml) or pass --fake", err=True)
        raise typer.Exit(code=1) from error


def _reranker(settings: Settings, fake: bool) -> Reranker:
    """Load the reranker (or its fake) with the configured backend."""
    from morocco_legal_rag.index.models import (
        BgeReranker,
        OnnxHubReranker,
        OnnxInt8Reranker,
        OverlapReranker,
        set_torch_threads,
    )

    if fake:
        return OverlapReranker()
    try:  # pragma: no cover - needs the ml extra and model downloads
        set_torch_threads(settings.torch_threads)
        if settings.reranker_backend == "onnx-int8":
            return OnnxInt8Reranker(
                settings.reranker_model,
                settings.reranker_revision,
                cache_dir=settings.data_dir / "models" / "onnx",
                max_tokens=settings.rerank_max_tokens,
                threads=settings.torch_threads,
            )
        if settings.reranker_backend == "onnx-hub":
            return OnnxHubReranker(
                settings.reranker_model,
                settings.reranker_revision,
                max_tokens=settings.rerank_max_tokens,
                threads=settings.torch_threads,
            )
        return BgeReranker(
            settings.reranker_model,
            settings.reranker_revision,
            max_tokens=settings.rerank_max_tokens,
        )
    except ImportError as error:  # pragma: no cover
        typer.echo(f"{error}: install the ml extra (uv sync --extra ml) or pass --fake", err=True)
        raise typer.Exit(code=1) from error


def _models(
    settings: Settings, fake: bool, *, embedder: Embedder | None = None
) -> tuple[Embedder, Reranker]:
    """Load the embedder (unless one is given) and reranker once for the whole command."""
    reranker = _reranker(settings, fake)
    return embedder or _embedder(settings, fake), reranker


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
def index(
    fake: FakeOption = False,
    full: Annotated[
        bool, typer.Option("--full", help="Re-embed every law instead of only the changed ones.")
    ] = False,
) -> None:
    """Update the hybrid index (BM25 per law and language + dense in Qdrant), law by law.

    Only laws whose chunks.jsonl changed are re-embedded; removed laws are deleted. A new
    embedder, or --full, rebuilds everything. With --fake the index goes to <INDEX_DIR>-fake
    and <QDRANT_PATH>-fake, never the real paths.
    """
    from morocco_legal_rag.index.store import IndexUnavailableError, chunk_files, update_index

    settings = Settings().for_models(fake=fake)
    if not chunk_files(settings.processed_dir):
        typer.echo(f"no chunks under {settings.processed_dir}: run `mlrag chunk` first", err=True)
        raise typer.Exit(code=1)
    embedder, _ = _models(settings, fake)
    start = time.perf_counter()
    try:
        manifest, done = update_index(
            settings.processed_dir,
            embedder,
            index_dir=settings.index_dir,
            qdrant_path=settings.qdrant_path,
            ar_prefixes=settings.bm25_ar_prefixes,
            fr_analyzer=settings.bm25_fr_analyzer,
            full=full,
        )
    except IndexUnavailableError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    finally:
        _release(embedder)
    elapsed = time.perf_counter() - start
    parts = [
        f"{label}: {', '.join(laws)}"
        for label, laws in (
            ("full rebuild" if done.full else "embedded", done.embedded),
            ("BM25 only", done.bm25_only),
            ("removed", done.removed),
            ("unchanged", done.unchanged),
        )
        if laws
    ]
    typer.echo(
        f"{'; '.join(parts)}. Index: {manifest.chunks} chunks over {len(manifest.laws)} laws, "
        f"{manifest.embedder}, {elapsed:.1f} s, in {settings.index_dir}; {_peak_ram()}"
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
    out: Annotated[Path, typer.Option(help="Markdown report.")] = Path("samples/smoke.md"),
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
    from morocco_legal_rag.generate.llm import FAULTS, LLMStopError, make_llm, serving_llms
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.search import Retriever

    settings = Settings().for_models(fake=fake)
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
        if fault is not None:  # a fault shows enforcement at work: no fallback
            answerer = Answerer(settings, retriever, make_llm(settings, fault))
        else:  # the configured LLM; the extractive fallback without one or when it fails
            answerer = Answerer(settings, retriever, *serving_llms(settings))
        answer = answerer.ask(question)
    except LLMStopError as error:
        typer.echo(f"no answer: {error}", err=True)
        raise typer.Exit(code=1) from error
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
    questions: Annotated[Path, typer.Option(help="Samples YAML.")] = Path("data/eval/samples.yaml"),
    out: Annotated[Path, typer.Option(help="Markdown answers file (replaced).")] = Path(
        "samples/answers.md"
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
    from morocco_legal_rag.generate.llm import LLMStopError, make_llm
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
        llm = make_llm(settings)
        results = run_samples(sample_list, settings, retriever, llm)
    except LLMStopError as error:
        typer.echo(f"stopped: {error} (answers so far are cached)", err=True)
        raise typer.Exit(code=3) from error
    finally:
        retriever.close()
        _release(embedder, reranker)
    peak = _peak_ram()
    intro = [
        f"Generated by `mlrag samples` from `{questions.as_posix()}`: embedder "
        f"`{embedder.name}`, reranker `{reranker.name}` ({settings.rerank_candidates} "
        f"candidates, {settings.rerank_max_tokens} tokens, {settings.torch_threads} torch "
        f"threads), answers by `{llm.name}`, refusal threshold {settings.refusal_threshold}.",
        "",
        f"Darija lexicon: {_lexicon_status(settings)}. Process {peak}.",
    ]
    usage_line = getattr(llm, "usage_line", None)
    if usage_line is not None:
        intro += ["", f"Answer model: {usage_line()}."]
        typer.echo(usage_line())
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


@app.command()
def golden(
    path: Annotated[Path, typer.Option("--golden", "--path", help="Golden set YAML.")] = Path(
        "data/eval/golden.yaml"
    ),
    batch: Annotated[
        int | None, typer.Option(min=1, help="Render review batch N (20 entries each).")
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Markdown review sheet for --batch.")] = None,
) -> None:
    """Check the golden set (5-word leaks, unknown articles) and render a review batch."""
    from morocco_legal_rag.article_ref import article_key
    from morocco_legal_rag.chunking.build import read_articles
    from morocco_legal_rag.evaluation.golden import check_golden, load_golden, render_entries

    settings = Settings()
    golden_set = load_golden(path)
    articles = {
        article_key(a.law_id, a.article_number): a
        for file in sorted(settings.processed_dir.glob("*/articles.jsonl"))
        for a in read_articles(file)
    }
    if not articles:
        typer.echo(f"no articles under {settings.processed_dir}: run `mlrag ingest`", err=True)
        raise typer.Exit(code=1)
    reviewed = len(golden_set.reviewed)
    typer.echo(f"{len(golden_set.entries)} entries, {reviewed} reviewed")
    if batch is not None:
        entries = golden_set.batch(batch)
        target = out or Path(f"samples/golden_batch{batch}.md")
        target.parent.mkdir(parents=True, exist_ok=True)
        sheet = render_entries(entries, articles, f"Golden set, batch {batch} (review sheet)")
        target.write_text(sheet + "\n", encoding="utf-8", newline="\n")
        typer.echo(f"batch {batch}: {len(entries)} entries written to {target}")
    problems = check_golden(golden_set, articles)
    for entry_id, issues in problems.items():
        for issue in issues:
            typer.echo(f"{entry_id}: {issue}", err=True)
    if problems:
        raise typer.Exit(code=1)
    typer.echo("no leaks (5-word runs) and every expected article exists")


def _utf8_output() -> None:
    """Print Arabic on a Windows console whose code page (cp1252) cannot encode it."""
    import sys

    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        reconfigure = getattr(stream, "reconfigure", None)
        if encoding != "utf8" and reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


@app.command("lexicon-import")
def lexicon_import(
    sheet: Annotated[Path, typer.Argument(help="Filled review sheet (CSV, UTF-8).")],
    lexicon_path: Annotated[
        Path | None, typer.Option("--lexicon", help="Lexicon YAML (default DARIJA_LEXICON).")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Write without asking.")] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the changes, write nothing.")
    ] = False,
) -> None:
    """Apply the decisions of a lexicon review sheet: ok, fix (my_fix) or delete.

    ok -> reviewed; fix -> my_fix applied, then reviewed (my_fix is a new MSA term, or
    field=value pairs separated by ';' among darija, msa, fr); delete -> removed; empty ->
    unchanged. A sheet with an 'arabizi' column (samples/arabizi_review.csv) reviews the
    Arabizi variants instead: ok -> variants reviewed; fix -> my_fix is the new list of
    variants (comma-separated); delete -> the term keeps no variants. The changes are shown
    before anything is written.
    """
    from morocco_legal_rag.lang.lexicon_review import (
        ReviewSheetError,
        plan_import,
        read_sheet,
        summary,
        write_plan,
    )

    _utf8_output()
    target = lexicon_path or Settings().darija_lexicon
    try:
        plan = plan_import(target, read_sheet(sheet))
    except (ReviewSheetError, OSError) as error:
        typer.echo(f"nothing written: {error}", err=True)
        raise typer.Exit(code=1) from error
    for line in summary(plan):
        typer.echo(line)
    if not plan.changes:
        typer.echo("no decisions to apply")
        return
    if dry_run:
        typer.echo("dry run: nothing written")
        return
    if not yes and not typer.confirm(f"Write these changes to {target}?"):
        typer.echo("nothing written")
        raise typer.Exit(code=1)
    write_plan(plan, target)
    typer.echo(f"{target} updated; run `mlrag review-todo` to refresh docs/REVIEW_TODO.md")


@app.command("review-todo")
def review_todo(
    out: Annotated[Path, typer.Option(help="Checklist file.")] = Path("docs/REVIEW_TODO.md"),
    golden_path: Annotated[Path, typer.Option("--golden", help="Golden set YAML.")] = Path(
        "data/eval/golden.yaml"
    ),
    verify: Annotated[Path, typer.Option(help="Facts to verify.")] = Path("docs/VERIFY.md"),
) -> None:
    """Write docs/REVIEW_TODO.md: golden drafts, unreviewed lexicon entries and facts to verify."""
    from morocco_legal_rag.evaluation.golden import load_golden
    from morocco_legal_rag.evaluation.review import write_review_todo
    from morocco_legal_rag.lang.darija import Lexicon

    settings = Settings()
    lexicon = Lexicon.load(settings.darija_lexicon) if settings.darija_lexicon.is_file() else None
    golden_set = load_golden(golden_path)
    write_review_todo(golden_set, lexicon, verify, out)
    drafts = len(golden_set.entries) - len(golden_set.reviewed)
    waiting = len([e for e in lexicon.entries if e.status != "reviewed"]) if lexicon else 0
    typer.echo(f"{out}: {drafts} golden drafts, {waiting} lexicon entries, plus VERIFY.md items")


@app.command("eval")
def evaluate(
    golden_path: Annotated[Path, typer.Option("--golden", help="Golden set YAML.")] = Path(
        "data/eval/golden.yaml"
    ),
    min_status: Annotated[
        str,
        typer.Option(
            help="Least-reviewed golden status used: reviewed (human sign-off), ai-reviewed "
            "(also AI-reviewed entries) or draft (every entry but the rejected; provisional).",
        ),
    ] = "reviewed",
    include_drafts: Annotated[
        bool, typer.Option(help="Same as --min-status draft (provisional metrics).")
    ] = False,
    include_unreviewed_lexicon: Annotated[
        bool,
        typer.Option(
            help="Rewrite Darija and Arabizi with every lexicon entry and variant (provisional)."
        ),
    ] = False,
    candidates: Annotated[
        int | None, typer.Option(min=1, help="Reranked candidates (default RERANK_CANDIDATES).")
    ] = None,
    threads: Annotated[
        int | None, typer.Option(min=1, help="CPU threads of the models (default TORCH_THREADS).")
    ] = None,
    reranker_backend: Annotated[
        str | None, typer.Option(help="onnx-int8, onnx-hub or fp32 (default RERANKER_BACKEND).")
    ] = None,
    rewriter: Annotated[
        str | None,
        typer.Option(help="auto, mock, llm, llm+lexicon or off (default QUERY_REWRITER)."),
    ] = None,
    pool_extra: Annotated[
        int | None,
        typer.Option(min=0, help="Also rerank each ranking's top N (default RERANK_POOL_EXTRA)."),
    ] = None,
    rerank_query: Annotated[
        str | None,
        typer.Option(
            help="all, rewrites or msa: the reranker queries of LLM rewrites "
            "(default RERANK_QUERY)."
        ),
    ] = None,
    condense: Annotated[
        bool | None,
        typer.Option(
            "--condense/--no-condense",
            help="Mock rewriter: condense long questions (default REWRITE_CONDENSE).",
        ),
    ] = None,
    limit: Annotated[int | None, typer.Option(min=1, help="Only the first N entries.")] = None,
    language: Annotated[
        list[str] | None,
        typer.Option(
            help="Only golden questions in this language (fr, ar, darija, arabizi); repeatable. "
            "Other questions are not run at all."
        ),
    ] = None,
    ids: Annotated[
        list[str] | None,
        typer.Option("--id", help="Only this golden question (e.g. g012); repeatable."),
    ] = None,
    label: Annotated[str | None, typer.Option(help="Suffix of the report file names.")] = None,
    out_dir: Annotated[
        Path | None,
        typer.Option(help="Report folder (default docs/results, or docs/results/provisional)."),
    ] = None,
    cache: Annotated[
        bool,
        typer.Option(help="Reuse retrieval candidates from data/cache/eval_candidates.jsonl."),
    ] = True,
    candidates_only: Annotated[
        bool,
        typer.Option(
            help="Only fill the candidate cache (embedder loaded, no reranker), then stop."
        ),
    ] = False,
    fresh: Annotated[
        bool, typer.Option(help="Ignore rows saved by an earlier run with the same settings.")
    ] = False,
    min_free_mib: Annotated[
        int, typer.Option(help="Stop when free RAM drops below this (MiB); 0 disables.")
    ] = 2048,
    fake: FakeOption = False,
) -> None:
    """Evaluate retrieval and answers on the golden set (reviewed entries only by default).

    Answers are written by the configured LLM (LLM_PROVIDER; extractive without one). Its
    answers are cached and rows saved as they finish: when the daily quota is spent (or the
    model refused), the run stops with exit code 3, and the same command resumes later.

    Retrieval candidates (lookup, BM25, dense, fusion) are cached per query, so reranker
    comparisons recompute only the reranking; when every query is cached, the embedding
    model is not even loaded.
    """
    from typing import get_args

    from morocco_legal_rag.evaluation.golden import GoldenLanguage, MinStatus, load_golden
    from morocco_legal_rag.evaluation.harness import run_eval, write_report
    from morocco_legal_rag.index.models import CachedOnlyEmbedder
    from morocco_legal_rag.index.store import IndexUnavailableError, read_manifest
    from morocco_legal_rag.lang.darija import Lexicon
    from morocco_legal_rag.retrieve.cache import (
        CandidateCache,
        cache_meta,
        manifest_digest,
    )
    from morocco_legal_rag.retrieve.rewrite import make_rewriter
    from morocco_legal_rag.retrieve.search import Retriever
    from morocco_legal_rag.utils.memory import available_mb, peak_rss_mb

    overrides: dict[str, object] = {}
    if candidates is not None:
        overrides["rerank_candidates"] = candidates
    if threads is not None:
        overrides["torch_threads"] = threads
    if reranker_backend is not None:
        overrides["reranker_backend"] = reranker_backend
    rewriter = _rewriter_option(rewriter)
    if rewriter is not None:
        overrides["query_rewriter"] = rewriter
    if pool_extra is not None:
        overrides["rerank_pool_extra"] = pool_extra
    if rerank_query is not None:
        if rerank_query not in ("all", "rewrites", "msa"):
            typer.echo("--rerank-query is all, rewrites or msa", err=True)
            raise typer.Exit(code=2)
        overrides["rerank_query"] = rerank_query
    if condense is not None:
        overrides["rewrite_condense"] = condense
    settings = Settings().for_models(fake=fake).model_copy(update=overrides)
    if settings.llm_rate_limit_wait == 0:
        settings = settings.model_copy(update={"llm_rate_limit_wait": EVAL_RATE_LIMIT_WAIT})
    if settings.query_rewriter not in REWRITERS:
        typer.echo(f"--rewriter is {', '.join(REWRITERS)}", err=True)
        raise typer.Exit(code=2)
    if settings.query_rewriter.startswith("llm") and settings.rewriter_endpoint is None:
        typer.echo(
            f"--rewriter {settings.query_rewriter} needs a rewriter model: set LLM_PROVIDER "
            "and LLM_MODEL (or REWRITER_*) in .env",
            err=True,
        )
        raise typer.Exit(code=2)
    golden_set = load_golden(golden_path)
    statuses: dict[str, MinStatus] = {
        "reviewed": "reviewed",
        "ai-reviewed": "ai-reviewed",
        "draft": "draft",
    }
    status = statuses.get("draft" if include_drafts else min_status)
    if status is None:
        typer.echo("--min-status is reviewed, ai-reviewed or draft", err=True)
        raise typer.Exit(code=2)
    unknown = sorted(set(language or []) - set(get_args(GoldenLanguage)))
    if unknown:
        typer.echo(
            f"--language {', '.join(unknown)}: use {', '.join(get_args(GoldenLanguage))}",
            err=True,
        )
        raise typer.Exit(code=2)
    selected = golden_set.at_least(status, language)
    if ids:
        missing = sorted(set(ids) - {e.id for e in selected})
        if missing:
            typer.echo(f"--id {', '.join(missing)}: not among the selected entries", err=True)
            raise typer.Exit(code=2)
        selected = [e for e in selected if e.id in ids]
    if not selected:
        typer.echo(
            f"no golden entries at --min-status {min_status} ({len(golden_set.entries)} in all): "
            "review them, or lower --min-status",
            err=True,
        )
        raise typer.Exit(code=1)
    lexicon = Lexicon.load(settings.darija_lexicon) if settings.darija_lexicon.is_file() else None
    lexicon_status = _lexicon_status(settings)
    if include_unreviewed_lexicon and lexicon is not None:
        lexicon = Lexicon(
            entries=[
                e.model_copy(update={"status": "reviewed", "arabizi_status": "reviewed"})
                for e in lexicon.entries
                if e.status != "rejected"
            ]
        )
        lexicon_status += ", all entries used (--include-unreviewed-lexicon)"
    candidate_cache = None
    stand_in = None
    if cache:
        candidate_cache = CandidateCache(
            settings.data_dir / "cache" / f"eval_candidates{'-fake' if fake else ''}.jsonl",
            cache_meta(settings),
        )
        try:
            digest = manifest_digest(settings)
            index_embedder = read_manifest(settings.index_dir).embedder
        except (OSError, IndexUnavailableError):
            digest, index_embedder = "", ""
        chosen = selected[:limit] if limit else selected
        questions = [e.question for e in chosen]
        key_rewriter = make_rewriter(settings)
        if digest and all(
            candidate_cache.valid(
                _candidate_key(q, settings, lexicon, digest, key_rewriter), settings, digest
            )
            for q in questions
        ):
            stand_in = CachedOnlyEmbedder(index_embedder, fake=fake)
            typer.echo("all candidates cached: the embedding model is not loaded", err=True)
    if candidates_only:
        _fill_cache(
            settings, fake, candidate_cache, selected[:limit] if limit else selected, lexicon
        )
        return
    embedder, reranker = _models(settings, fake, embedder=stand_in)
    try:
        retriever = Retriever.open(settings, embedder, reranker)
    except IndexUnavailableError as error:
        _release(embedder, reranker)
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    retriever.lexicon = lexicon
    from morocco_legal_rag.generate.llm import LLMStopError, make_llm

    llm = make_llm(settings)
    usage_line = getattr(llm, "usage_line", None)
    # Rows are saved as they finish, so a rerun of the same command resumes after a timeout.
    suffix = (
        f"{label or 'default'}{'-limit' + str(limit) if limit else ''}{'-fake' if fake else ''}"
    )
    rows_path = settings.data_dir / "cache" / f"eval_rows-{suffix}.jsonl" if cache else None
    if fresh and rows_path is not None:
        rows_path.unlink(missing_ok=True)

    def progress(done: int, total: int) -> None:
        free = available_mb()
        if min_free_mib and free is not None and free < min_free_mib:
            typer.echo(
                f"stopped after {done}/{total}: free RAM {free:,.0f} MiB < {min_free_mib} MiB "
                "(cached candidates are kept)",
                err=True,
            )
            raise typer.Exit(code=3)
        if done % 10 == 0 or done == total:
            typer.echo(f"{done}/{total}, free RAM {free or 0:,.0f} MiB", err=True)

    try:
        report = run_eval(
            golden_set,
            settings,
            retriever,
            min_status=status,
            include_unreviewed_lexicon=include_unreviewed_lexicon,
            lexicon=lexicon_status,
            limit=limit,
            label=label,
            progress=progress,
            cache=candidate_cache,
            rows_path=rows_path,
            languages=language,
            ids=ids,
            llm=llm,
        )
    except LLMStopError as error:
        saved = max(_count_lines(rows_path) - 1, 0)  # the first line is the run fingerprint
        typer.echo(
            f"stopped: {error}. {saved} rows saved in {rows_path}"
            + (f"; {usage_line()}" if usage_line else "")
            + ". Rerun the same command to resume (saved rows and cached answers are reused).",
            err=True,
        )
        raise typer.Exit(code=3) from error
    finally:
        retriever.close()
        _release(embedder, reranker)
    report.peak_ram_mib = peak_rss_mb()
    if usage_line is not None:
        report.llm_usage = usage_line()
        typer.echo(report.llm_usage)
    folder = out_dir or (
        Path("docs/results/provisional") if report.provisional else Path("docs/results")
    )
    md, js = write_report(report, folder)
    overall = report.summary()["overall"]
    assert isinstance(overall, dict)
    if report.provisional:
        typer.echo("PROVISIONAL: unreviewed golden set or lexicon")
    typer.echo(
        f"{report.used} questions: recall@5 {overall['recall@5_final']:.0%}, correct refusal "
        f"{overall['correct_refusal_rate'] or 0:.0%}, false refusal "
        f"{overall['false_refusal_rate'] or 0:.0%}; report {md} and {js}; {_peak_ram()}"
    )


def _count_lines(path: Path | None) -> int:
    if path is None or not path.is_file():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _fill_cache(
    settings: Settings,
    fake: bool,
    cache: CandidateCache | None,
    entries: list[GoldenEntry],
    lexicon: Lexicon | None,
) -> None:
    """Compute and cache the retrieval candidates of ``entries`` with the embedder only."""
    from morocco_legal_rag.index.models import NoReranker
    from morocco_legal_rag.index.store import IndexUnavailableError
    from morocco_legal_rag.retrieve.cache import candidates_key, manifest_digest
    from morocco_legal_rag.retrieve.search import Retriever
    from morocco_legal_rag.utils.memory import available_mb

    if cache is None:
        typer.echo("--candidates-only needs the cache (drop --no-cache)", err=True)
        raise typer.Exit(code=1)
    embedder = _embedder(settings, fake)
    try:
        retriever = Retriever.open(settings, embedder, NoReranker(fake=embedder.fake))
    except IndexUnavailableError as error:
        _release(embedder)
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    retriever.lexicon = lexicon
    digest = manifest_digest(settings)
    computed = 0
    try:
        for entry in entries:
            # The retriever's own rewriter: the key and the search see the same rewrite.
            key = _candidate_key(entry.question, settings, lexicon, digest, retriever.rewriter)
            if not cache.valid(key, settings, digest):
                found = retriever.candidates(entry.question)
                cache.put(candidates_key(found, settings, digest), found)
                computed += 1
    finally:
        retriever.close()
        _release(embedder)
    free = available_mb()
    typer.echo(
        f"candidates: {computed} computed, {len(entries) - computed} already cached, in "
        f"{cache.path}; free RAM {free or 0:,.0f} MiB; {_peak_ram()}"
    )


@app.command("eval-rewrite")
def eval_rewrite(
    gold_path: Annotated[Path, typer.Option("--gold", help="Rewrite gold YAML.")] = Path(
        "data/eval/rewrite_gold.yaml"
    ),
    rewriter: Annotated[
        str | None,
        typer.Option(help="mock, llm or llm+lexicon (default QUERY_REWRITER)."),
    ] = None,
) -> None:
    """Check query rewrites against human MSA references (data/eval/rewrite_gold.yaml).

    A rewrite passes when it keeps the key legal terms and every number of the reference
    and adds no number. Prints the pass rate and every failure.
    """
    from morocco_legal_rag.evaluation.rewrite_eval import RewriteGold, RewriteReport, check_pair
    from morocco_legal_rag.lang.darija import Lexicon, analyze
    from morocco_legal_rag.retrieve.rewrite import make_rewriter

    _utf8_output()
    try:
        rewriter = _rewriter_option(rewriter)
        settings = Settings(query_rewriter=rewriter) if rewriter else Settings()
        if settings.llm_rate_limit_wait == 0:
            settings = settings.model_copy(update={"llm_rate_limit_wait": EVAL_RATE_LIMIT_WAIT})
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error
    gold = RewriteGold.load(gold_path)
    lexicon = Lexicon.load(settings.darija_lexicon) if settings.darija_lexicon.is_file() else None
    active = make_rewriter(settings)
    results = []
    for pair in gold.pairs:
        if not pair.filled:
            continue
        rewrite = active.rewrite(pair.question, analyze(pair.question, lexicon)) if active else None
        results.append(check_pair(pair, rewrite.text if rewrite else None))
    report = RewriteReport(active.name if active else "off", len(gold.pairs), results)
    for line in report.render():
        typer.echo(line)
    fallbacks = getattr(active, "fallbacks", 0)
    if fallbacks:
        typer.echo(f"{fallbacks} LLM rewrites fell back to the lexicon (see the log)")


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Interface to listen on.")] = "127.0.0.1",
    port: Annotated[
        int | None, typer.Option(min=1, max=65535, help="Port (default API_PORT, 8010).")
    ] = None,
    fake: FakeOption = False,
) -> None:
    """Start the API (needs the api extra): one process, models loaded once."""
    try:
        import uvicorn
    except ImportError as error:  # pragma: no cover - the api extra is not installed
        typer.echo("the API needs the api extra: uv sync --extra api", err=True)
        raise typer.Exit(code=1) from error
    from morocco_legal_rag.api.app import create_app

    settings = Settings()
    configure_logging(settings.log_level)
    # One worker: local Qdrant holds a file lock, and the models fit in memory once.
    uvicorn.run(
        create_app(fake=fake),
        host=host,
        port=port or settings.api_port,
        workers=1,
        log_level="info",
    )


def _candidate_key(
    question: str,
    settings: Settings,
    lexicon: Lexicon | None,
    digest: str,
    rewriter: QueryRewriter | None = None,
) -> str:
    """The candidate-cache key of ``question``, with the rewrite searched alongside it."""
    from morocco_legal_rag.retrieve.cache import cache_key
    from morocco_legal_rag.retrieve.rewrite import rewrite_query

    darija, rewrite = rewrite_query(question, lexicon, rewriter)
    return cache_key(
        question,
        settings,
        rewrite.cache_text if rewrite else None,
        digest,
        arabizi=darija.is_arabizi,
    )


@app.command()
def warmup(fake: FakeOption = False) -> None:
    """Download the models and build the int8 reranker export once (containers, Spaces)."""
    settings = Settings().for_models(fake=fake)
    start = time.perf_counter()
    embedder, reranker = _models(settings, fake)
    typer.echo(
        f"models ready in {time.perf_counter() - start:.1f} s: {embedder.name}, {reranker.name}"
    )
    _release(embedder, reranker)


@app.command()
def ui(
    api_url: Annotated[
        str | None,
        typer.Option(help="The API the page calls (default API_URL, else the local API_PORT)."),
    ] = None,
    port: Annotated[
        int | None, typer.Option(min=1, max=65535, help="Port of the page (default UI_PORT, 8510).")
    ] = None,
    host: Annotated[str, typer.Option(help="Interface to listen on.")] = "127.0.0.1",
) -> None:
    """Start the Streamlit web page (needs the ui extra); start the API first."""
    import os
    import subprocess
    import sys

    settings = Settings()
    port = port or settings.ui_port
    api_url = api_url or os.environ.get("API_URL") or f"http://127.0.0.1:{settings.api_port}"

    page = Path(__file__).parent / "ui" / "app.py"
    command = [sys.executable, "-m", "streamlit", "run", str(page), "--server.port", str(port)]
    command += ["--server.address", host, "--server.headless", "true"]
    command += ["--browser.gatherUsageStats", "false"]  # headless: no first-run email prompt
    command += ["--client.toolbarMode", "viewer"]  # no Stop / Deploy developer menu
    raise typer.Exit(subprocess.call(command, env={**os.environ, "API_URL": api_url}))


@app.command()
def judge(
    report: Annotated[
        list[Path] | None,
        typer.Option(help="Eval report JSON whose rows keep their answers; repeatable."),
    ] = None,
    answers: Annotated[
        list[Path] | None,
        typer.Option(help="JSON list of extra answers to judge (JudgeItem fields); repeatable."),
    ] = None,
    golden_path: Annotated[Path, typer.Option("--golden", help="Golden set (key facts).")] = Path(
        "data/eval/golden.yaml"
    ),
    out: Annotated[Path, typer.Option(help="Verdicts (.json) and summary (.md).")] = Path(
        "docs/results/judge"
    ),
    limit: Annotated[int | None, typer.Option(min=1, help="Only the first N answers.")] = None,
    only: Annotated[
        Path | None,
        typer.Option(help="Judge only these ids: a calibration .key.json or one id per line."),
    ] = None,
    cache_only: Annotated[
        bool,
        typer.Option(help="No calls: report cached verdicts, the rest as not judged yet."),
    ] = False,
) -> None:
    """Judge saved answers with the LLM judge (faithfulness, completeness, language)."""
    from morocco_legal_rag.evaluation.golden import load_golden
    from morocco_legal_rag.evaluation.judge import (
        NOT_JUDGED_YET,
        ChatJudge,
        JudgeCache,
        JudgeItem,
        JudgeStopError,
        items_from_report,
    )
    from morocco_legal_rag.evaluation.judge_report import judge_items, write_judge_report

    settings = Settings()
    endpoint = settings.judge_endpoint
    if endpoint is None or endpoint.provider != "openai_compatible":
        typer.echo(
            "mlrag judge needs an OpenAI-compatible judge model: set JUDGE_PROVIDER="
            "openai_compatible, JUDGE_BASE_URL, JUDGE_MODEL and JUDGE_API_KEY in .env "
            "(or the LLM_* values)",
            err=True,
        )
        raise typer.Exit(code=2)
    facts = {e.id: list(e.key_facts) for e in load_golden(golden_path).entries}
    items: list[JudgeItem] = []
    for path in report or []:
        items += items_from_report(json.loads(path.read_text(encoding="utf-8")), facts)
    for path in answers or []:
        items += [JudgeItem(**i) for i in json.loads(path.read_text(encoding="utf-8"))]
    if not items:
        typer.echo("no answers to judge: pass --report (rows with answers) or --answers", err=True)
        raise typer.Exit(code=1)
    if only is not None:
        wanted = _id_list(only)
        items = [i for i in items if i.id in wanted]
        missing = wanted - {i.id for i in items}
        if missing:
            typer.echo(f"not among the answers: {', '.join(sorted(missing))}", err=True)
            raise typer.Exit(code=1)
    items = items[:limit] if limit else items
    judge_ = ChatJudge(
        endpoint.api_key,
        model=endpoint.model,
        base_url=endpoint.base_url,
        extra_body=endpoint.extra_body,
        timeout=endpoint.timeout,
        cache=JudgeCache(settings.judge_cache),
        rpm=settings.judge_rpm,
        tpm=settings.judge_tpm,
        cache_only=cache_only,
    )

    def progress(done: int, total: int) -> None:
        if done % 20 == 0 or done == total:
            typer.echo(f"{done}/{total}; {judge_.usage_line()}", err=True)

    try:
        results = judge_items(items, judge_, progress)
    except JudgeStopError as error:
        typer.echo(f"stopped: {error}. Verdicts so far are cached; rerun to resume.", err=True)
        raise typer.Exit(code=3) from error
    pending = sum(r.get("error") == NOT_JUDGED_YET for r in results)
    note = f"Partial: {len(results) - pending}/{len(results)} judged" if pending else ""
    md, js = write_judge_report(
        results, out, judge_name=judge_.name, usage=judge_.usage_line(), note=note
    )
    failed = sum("error" in r for r in results)
    typer.echo(f"{len(results)} answers judged ({failed} failed); report {md} and {js}")


@app.command("judge-calibration")
def judge_calibration(
    judged: Annotated[Path, typer.Option(help="Verdicts from mlrag judge.")] = Path(
        "docs/results/judge.json"
    ),
    out: Annotated[
        Path, typer.Option(help="CSV to label (a .key.json is written next to it).")
    ] = Path("samples/judge_calibration.csv"),
    size: Annotated[int, typer.Option(min=1, help="Answers to label.")] = 30,
    include: Annotated[
        list[str] | None, typer.Option(help="Judged item to include (e.g. mock:g012); repeatable.")
    ] = None,
    min_unfaithful: Annotated[
        int, typer.Option(min=0, help="At least this many answers the judge marked unfaithful.")
    ] = 3,
    known: Annotated[
        list[str] | None,
        typer.Option(help="Known case to include, scored apart (e.g. a prompt-design example)."),
    ] = None,
    exclude_file: Annotated[
        Path | None,
        typer.Option(help="Ids never drawn, one per line (# comments), e.g. the prompt trial set."),
    ] = None,
) -> None:
    """Export a blind sample of judged answers for human labels (faithful, complete)."""
    from morocco_legal_rag.evaluation.judge_report import export_calibration

    results = json.loads(judged.read_text(encoding="utf-8"))["items"]
    exclude = []
    if exclude_file is not None:
        lines = exclude_file.read_text(encoding="utf-8").splitlines()
        exclude = [s.strip() for s in lines if s.strip() and not s.lstrip().startswith("#")]
    try:
        key, chosen = export_calibration(
            results,
            out,
            size=size,
            must=include or [],
            known=known or [],
            exclude=exclude,
            min_unfaithful=min_unfaithful,
        )
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    unfaithful = sum(not r["verdict"]["faithful"] for r in chosen if r["id"] not in (known or []))
    systems = ", ".join(
        f"{s} {sum(r['system'] == s for r in chosen)}"
        for s in sorted({r["system"] for r in chosen})
    )
    typer.echo(
        f"{len(chosen)} answers ({systems}; {unfaithful} judged unfaithful) written to {out}; "
        f"key in {key} (do not open it before labelling)"
    )


@app.command("judge-agreement")
def judge_agreement(
    labelled: Annotated[Path, typer.Option(help="The labelled calibration CSV.")] = Path(
        "samples/judge_calibration.csv"
    ),
    key: Annotated[Path, typer.Option(help="Its key file.")] = Path(
        "samples/judge_calibration.key.json"
    ),
    out: Annotated[Path, typer.Option(help="Markdown report.")] = Path(
        "docs/results/judge-calibration.md"
    ),
    annotator: Annotated[
        str, typer.Option(help="Who labelled, as it must be reported (e.g. 'Claude').")
    ] = "human",
    title: Annotated[str, typer.Option(help="Report title.")] = "Judge calibration",
    verdicts: Annotated[
        Path | None,
        typer.Option(help="Score these verdicts (mlrag judge JSON) instead of the key's."),
    ] = None,
) -> None:
    """Agreement and Cohen's kappa between the calibration labels and the judge."""
    from morocco_legal_rag.evaluation.judge_report import (
        calibration_agreement,
        write_calibration_report,
    )

    try:
        override = None
        if verdicts is not None:
            judged = json.loads(verdicts.read_text(encoding="utf-8"))["items"]
            override = {r["id"]: r["verdict"] for r in judged if "verdict" in r}
        result = calibration_agreement(labelled, key, verdicts=override)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    judges = sorted({e["verdict"].get("model", "?") for e in result["counted"] + result["known"]})
    path = write_calibration_report(
        result, out, title=title, annotator=annotator, judge=", ".join(judges)
    )
    for lab, s in result["labels"].items():
        kappa = "undefined" if s["kappa"] is None else f"{s['kappa']:.2f}"
        typer.echo(f"{lab}: agreement {s['agreement']:.0%} on {s['n']} rows, kappa {kappa}")
    typer.echo(f"report {path}")


def _id_list(path: Path) -> set[str]:
    """Ids from a calibration key file (.json) or a text file (one per line, # comments)."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return {str(k["id"]) for k in json.loads(text)}
    return {s.strip() for s in text.splitlines() if s.strip() and not s.lstrip().startswith("#")}


if __name__ == "__main__":
    app()
