# morocco-legal-rag

Retrieval-augmented question answering over Moroccan law, in French, Arabic and Darija.
Every answer cites the exact article it relies on, or says it could not find one.

> **Status: phase 8 of 10 (API, demo page, Docker).** Answers are extractive: direct
> quotes from the official texts, chosen by retrieval, with no rephrasing by a language
> model yet (phase 10). Claims in this README are limited to what tests or evaluation
> numbers back up.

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
| 6 | Evaluation harness + golden set | done (golden set AI-reviewed, 20 human-reviewed; see REVIEW_TODO.md) |
| 7 | More laws (law 09-08, decree 2-09-165, Code de la famille), Darija handling | done (lexicon AI-reviewed, 6 terms human-reviewed) |
| 8 | API, UI, Docker (demo on the current 4 texts) | done |
| 9 | Corpus expansion: Dahir des obligations et contrats, Constitution | planned |
| 10 | Gemini integration, final evaluation | planned |

## Results

> Golden set: 151 questions, AI-reviewed, human spot-check 20/20 sampled, 20/20 agreement
> (124 answerable, 27 with no answer in the texts; review in
> [`samples/review_report.md`](samples/review_report.md)). The refusal threshold was chosen
> on the same questions, hence the held-out figure below. Full report:
> [`docs/results/eval-ai-reviewed.md`](docs/results/eval-ai-reviewed.md) (`mlrag eval
> --min-status ai-reviewed`); analysis in [`RECOMMENDATIONS.md`](RECOMMENDATIONS.md).

| Measure | Value |
|---|---|
| Recall@5 (expected article in the top 5), hybrid + rerank | 83% (Arabic 88%, French 89%, Darija 33%) |
| Correct refusals (no-answer questions refused), held out | **82-89%** (93% on the questions the threshold was chosen on) |
| False refusals (answerable questions refused) | 25% (Arabic 9%, French 27%, Darija 92%) |
| Citation accuracy (cited article is an expected one) | 75% |
| Key-fact coverage (expected facts found in the quote; a lexical proxy) | 47% |
| Latency per question, in the container (16 CPUs, warm; not yet measured on a 2-vCPU Space) | median 1.9 s, p90 2.1 s |
| Memory of the API container | about 2.0 GiB (models and index loaded, after 38 questions) |

The held-out range comes from leave-one-out (89%) and 50/50 splits (82% on average): expect
that, not 93%, on new no-answer questions. Darija stays weak: only human-reviewed lexicon
terms rewrite queries, and 6 of 64 are.

## Demo

A FastAPI service and a Streamlit page (French or Arabic labels; Arabic shown right to left).
Each source opens the full article in Arabic and French side by side.

![Demo: a French and an Arabic question, an article opened in both languages, the Arabic labels](docs/demo.gif)

```bash
uv sync --extra ml --extra onnx --extra api --extra ui
uv run mlrag index            # once: builds the index from data/processed
uv run mlrag serve            # API on http://127.0.0.1:8010 (docs at /docs)
uv run mlrag ui               # page on http://127.0.0.1:8510
```

The ports come from `API_PORT` and `UI_PORT` in `.env` (defaults 8010 and 8510).
Or with Docker: `docker compose up --build` (same host ports). The image also runs
as a Hugging Face Space. See [`docs/DEPLOY.md`](docs/DEPLOY.md).

API: `POST /ask` (answer with sources, or a refusal with its reason), `GET /articles/{law}/{number}`,
`GET /laws`, `GET /queue`, `GET /health`, `GET /ready`. One question is answered at a
time; `/ask` allows 10 questions per minute per IP. `POST /search` (retrieval only) exists
only with `DEBUG_SEARCH=true`.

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
uv sync --frozen            # add --extra ml --extra onnx for the models (CPU PyTorch, ~1 GB),
                            # --extra api --extra ui for the demo
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
cp .env.example .env    # optional; defaults work without it
```

## Tasks

Every task has a `make` target and an equivalent `uv` command, so nothing depends on make
(useful on Windows).

| Task | make | Without make |
|---|---|---|
| Install | `make install` | `uv sync --frozen --extra api --extra ui`, then `uv run pre-commit install --hook-type pre-commit --hook-type commit-msg` |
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
| Serve API | `make serve` | `uv run python -m morocco_legal_rag.cli serve` (`--host`, `--port`, `--fake`) |
| Demo page | `make ui` | `uv run python -m morocco_legal_rag.cli ui` (`--api-url`, `--port`) |
| Download models | | `uv run python -m morocco_legal_rag.cli warmup` (containers, Spaces) |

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

`LLM_PROVIDER=gemini` exits with code 2 and a "not implemented yet" message (phase 10).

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
  ui/          Streamlit demo page (a client of the API)
eval/          golden set and metrics
tests/         pytest suite
docker/        container entrypoint (Dockerfile and docker-compose.yml at the root)
scripts/space/ index archive for the Docker build / Hugging Face Space
docs/          ARCHITECTURE · DATA · RETRIEVAL · EVAL · VERIFY · DEPLOY
```

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the design.

## Disclaimer

This project is not legal advice. Answers come from a limited set of indexed texts that
may be outdated. Check the official texts, or consult a qualified professional.

## License

[MIT](LICENSE)
