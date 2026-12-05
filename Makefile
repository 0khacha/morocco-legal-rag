# One command per task. Every target is a thin wrapper around `uv run`, so the same
# commands work without make (see "Tasks" in README.md).

.PHONY: install lint format typecheck test check precommit fetch ingest chunk index smoke samples eval serve ui clean

CLI = uv run python -m morocco_legal_rag.cli

install:
	uv sync --frozen --extra api --extra ui
	uv run pre-commit install --hook-type pre-commit --hook-type commit-msg

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:
	uv run pytest --cov --cov-report=term-missing

check: lint typecheck test

precommit:
	uv run pre-commit run --all-files

fetch:
	$(CLI) fetch

ingest:
	$(CLI) ingest

chunk:
	$(CLI) chunk

index:
	$(CLI) index

smoke:
	$(CLI) smoke

samples:
	$(CLI) samples --smoke-out samples/smoke.md

eval:
	$(CLI) eval

serve:
	$(CLI) serve

ui:
	$(CLI) ui

clean:
	uv run python -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('.mypy_cache', '.ruff_cache', '.pytest_cache', 'htmlcov', 'build', 'dist')]"
