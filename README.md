# morocco-legal-rag

Retrieval-augmented question answering over Moroccan law, in French, Arabic and Darija.
Every answer cites the exact article it relies on, or says it could not find one.

> **Status: phase 5 of 9 (generation).** Answers come from a deterministic mock LLM, not a
> real model yet (phase 10). Claims in this README
> are limited to what tests or evaluation numbers back up.

## Principles

- **No hallucinated law.** Every legal claim cites a retrieved chunk (law, number, article,
  source). Without relevant retrieval, the system refuses.
- **Arabic is authoritative.** French texts are translations; both are stored and linked by article.
- **Versioned sources.** Each document records its publication date, Bulletin Officiel number,
  amending texts and status (`in_force` / `amended` / `repealed`).
- **Official sources only**, recorded in [`data/manifest.yaml`](data/manifest.yaml).
  Unchecked facts are marked `TODO:verify` and tracked in [`docs/VERIFY.md`](docs/VERIFY.md).
- **Key-free by default.** All development and tests use a mock LLM.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Scaffold, tooling, CI | done |
| 2 | Ingestion + manifest (Code du travail) | done |
| 3 | Structure-aware chunking + metadata | done |
| 4 | Hybrid index (BM25 + dense, Qdrant) + reranker | done |
| 5 | Generation with MockLLM + citation enforcement | done |
| 6 | Evaluation harness + golden set | done (golden set awaiting review; see REVIEW_TODO.md) |
| 7 | More laws (law 09-08, decree 2-09-165, Code de la famille), Darija handling | done (lexicon awaiting review) |
| 8 | API, UI, Docker (demo on the current 4 texts) | planned |
| 9 | Corpus expansion: Dahir des obligations et contrats, Constitution | planned |
| 10 | Gemini integration, final evaluation | planned |

## Quickstart

Requires [uv](https://docs.astral.sh/uv/). uv installs the pinned Python 3.12 itself.

### System requirements

- **Tesseract OCR 5** with the Arabic (`ara`) and French (`fra`) language data. It is only
  used for PDF pages that have no text layer; the current corpus needs none. Without it,
  ingesting a scanned page fails with a clear error, and the OCR tests are skipped.
  - Windows: install from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki),
    then put `ara.traineddata` and `fra.traineddata` from
    [tessdata](https://github.com/tesseract-ocr/tessdata) in its `tessdata` folder.
  - Debian/Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-ara tesseract-ocr-fra`
  - macOS: `brew install tesseract tesseract-lang`
  - Check with `tesseract --list-langs`. If the binary is not on `PATH` (or in
    `C:\Program Files\Tesseract-OCR`), set `TESSERACT_CMD` to its full path.

```bash
uv sync --frozen            # add --extra ml --extra onnx for the models (CPU PyTorch, ~1 GB)
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
cp .env.example .env    # optional; defaults work without it
```

## Tasks

Every task has a `make` target and an equivalent `uv` command, so nothing depends on make
(useful on Windows).

| Task | make | Without make |
|---|---|---|
| Install | `make install` | `uv sync --frozen`, then `uv run pre-commit install --hook-type pre-commit --hook-type commit-msg` |
| Lint | `make lint` | `uv run ruff check .` and `uv run ruff format --check .` |
| Format | `make format` | `uv run ruff check --fix .` and `uv run ruff format .` |
| Type-check | `make typecheck` | `uv run mypy` |
| Test | `make test` | `uv run pytest --cov --cov-report=term-missing` |
| All checks | `make check` | lint, then type-check, then test |
| Pre-commit | `make precommit` | `uv run pre-commit run --all-files` |
| Ingest | `make ingest` | `uv run python -m morocco_legal_rag.cli ingest` (`--law`, `--dry-run`, `--preview 1,6`) |
| Chunk | `make chunk` | `uv run python -m morocco_legal_rag.cli chunk` (`--law`, `--budget 250`, `--preview 39`) |
| Index | `make index` | `uv run python -m morocco_legal_rag.cli index` (`--fake`: no model) |
| Search | | `uv run python -m morocco_legal_rag.cli search "…"` (`--verbose`, `--top-k`, `--candidates`) |
| Smoke set | `make smoke` | `uv run python -m morocco_legal_rag.cli smoke` (writes `samples/phase5_smoke.md`) |
| Ask | | `uv run python -m morocco_legal_rag.cli ask "…"` (`--verbose`, `--fault MODE`, `--out FILE`, `--fake`) |
| Samples | `make samples` | `uv run python -m morocco_legal_rag.cli samples --smoke-out samples/phase5_smoke.md` (sample answers + smoke set, one process) |
| Evaluate | `make eval` | `uv run python -m morocco_legal_rag.cli eval` |
| Serve API | `make serve` | `uv run python -m morocco_legal_rag.cli serve` |

`ingest` reads the PDFs listed in `data/manifest.yaml` from `data/raw/` (not committed: download
them from the `source_url` of each entry) and writes `data/processed/`; `chunk` then reads `articles.jsonl` and writes `chunks.jsonl`
(see `docs/DATA.md`); `index` builds `data/index/` and `data/qdrant/` from the chunks (see
`docs/RETRIEVAL.md`); `ask` answers with checked citations (see `docs/GENERATION.md`).
`chunk`, `index`, `search`, `smoke` and `ask` use BGE-M3 and
bge-reranker-v2-m3, downloaded once at pinned revisions, and need
`uv sync --extra ml --extra onnx` (the reranker runs as int8 ONNX by default;
`RERANKER_BACKEND=fp32` uses PyTorch and needs only `--extra ml`).
Tests that need the PDFs are skipped when they are missing; tests that need the models are
marked `slow` and run with `uv run pytest -m slow`. `--fake` commands use separate
`data/index-fake/` and `data/qdrant-fake/` directories and never touch the real index;
`TORCH_THREADS` (default: the number of physical cores) sets the CPU threads of the models.

Commands for later phases exit with code 2 and a "not implemented yet" message.

## Repository layout

```
data/          raw/ (gitignored sources) · processed/ · index/ · eval/ · manifest.yaml
src/morocco_legal_rag/
  ingest/      PDF → text, OCR fallback, AR/FR normalisation
  chunking/    Livre > Titre > Chapitre > Article chunks
  index/       BM25 + dense embeddings in local Qdrant
  retrieve/    RRF fusion + cross-encoder reranking
  generate/    LLM interface, prompts, citation enforcement
  lang/        language detection, Darija query rewriting
  api/         FastAPI service
eval/          golden set and metrics
tests/         pytest suite
app/           demo UI
docs/          ARCHITECTURE · DATA · RETRIEVAL · EVAL · VERIFY
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the design.

## Disclaimer

This project is not legal advice. Answers come from a limited set of indexed texts that
may be outdated. Check the official texts, or consult a qualified professional.

## License

[MIT](LICENSE)
