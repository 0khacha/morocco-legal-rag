# Contributing

## Setup

```bash
uv sync --frozen --extra ml --extra onnx --extra api --extra ui   # or just `uv sync` for the core
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
cp .env.example .env    # optional: the defaults work without it
```

The tests use fake models (hash embedder, word-overlap reranker): no download, no API key.

## Tasks

Each `make` target has a plain `uv` equivalent, so make is optional (on Windows, for one).

| Task | make | uv |
|---|---|---|
| Lint, types, tests | `make check` | `uv run ruff check . && uv run mypy && uv run pytest` |
| Format | `make format` | `uv run ruff check --fix . && uv run ruff format .` |
| Build the index | `make fetch ingest chunk index` | `uv run mlrag fetch`, `ingest`, `chunk`, `index` |
| Evaluate | `make eval` | `uv run mlrag eval` (`--min-status ai-reviewed`: the published set) |
| API, page | `make serve`, `make ui` | `uv run mlrag serve`, `uv run mlrag ui` |

`uv run mlrag --help` lists every command; `--fake` runs most of them without models.

## Before a pull request

```bash
make check    # ruff, mypy (strict) and pytest; the same checks run in CI
```

New code needs type hints, a docstring for every public function, and tests. Tests that
download or run real models are marked `slow` and skipped by default
(`uv run pytest -m slow` runs them).

## Commits

[Conventional Commits](https://www.conventionalcommits.org/): `feat(retrieve): …`,
`fix(ingest): …`, `docs: …`, `test: …`, `chore: …`. One logical change per commit. No
AI-attribution trailers (a `commit-msg` hook rejects them).

## Data

- **Never commit source PDFs, indexes, model files or caches.** `data/raw/`,
  `data/processed/`, `data/index*/`, `data/qdrant*/`, `data/models/`, `data/cache/` and
  `samples/` are gitignored. A new law goes into `data/manifest.yaml` with its official
  source, checksum and Bulletin Officiel reference; facts not yet checked are marked
  `TODO:verify` and listed in [`docs/VERIFY.md`](docs/VERIFY.md).
- Golden questions and lexicon entries start as `draft`; only `reviewed` entries count in
  the metrics. Run `mlrag review-todo` after a review session.
- An error in a law's text or metadata: open a "Data error in a law text" issue.
