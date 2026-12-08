"""Latency probe: time a fixed list of questions on the running service, for a Space.

The Space exposes only the page; the API listens inside the container. With
``LATENCY_PROBE=1`` (or a path to a JSON-lines file of ``{"id", "language", "question"}``),
the API answers the probe questions once after loading, in a background thread, and logs
each one's stage timings, then a summary per language group. Read them in the Space logs.

Two passes: ``first`` (empty caches: the LLM is called, every query is embedded) and
``repeat`` (the same questions again: rewrites and embeddings come from the caches; the
API's answer cache is not used here, a cached answer costs nothing). Logs carry the
question ids, never their text.
"""

from __future__ import annotations

import json
import logging
import statistics
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from morocco_legal_rag.api.app import Service

log = logging.getLogger(__name__)

DEFAULT_QUESTIONS = Path("scripts/space/probe_questions.jsonl")
GROUPS = {"fr": "fr/ar", "ar": "fr/ar", "darija": "darija/arabizi", "arabizi": "darija/arabizi"}
REPORTED = ("total", "rewrite", "embed", "retrieval", "rerank", "answer")


def probe_path(value: str) -> Path | None:
    """The questions file for a ``LATENCY_PROBE`` value; None when the probe is off."""
    value = value.strip()
    if value.lower() in ("", "0", "false", "no", "off"):
        return None
    if value.lower() in ("1", "true", "yes", "on"):
        return DEFAULT_QUESTIONS
    return Path(value)


def load_questions(path: Path) -> list[dict[str, str]]:
    """The probe questions, one JSON object per line."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def time_question(service: Service, question: str) -> dict[str, float]:
    """Stage times in milliseconds for one question, as the API answers it."""
    assert service.retriever is not None and service.answerer is not None
    started = time.perf_counter()
    found = service.retriever.candidates(question)
    result = service.retriever.rerank(found)
    before_answer = time.perf_counter()
    service.answerer.answer(question, result)
    done = time.perf_counter()
    stages = result.timings_ms
    return {
        "total": (done - started) * 1000,
        "rewrite": stages.get("rewrite", 0.0),
        "embed": stages.get("embed", 0.0),
        "retrieval": sum(stages.get(s, 0.0) for s in ("lookup", "bm25", "dense", "fusion")),
        "rerank": stages.get("rerank", 0.0),
        "answer": (done - before_answer) * 1000,
        "llm": float("llm" in result.rewrite_kinds),
        "fallback": float("fallback" in result.rewrite_kinds),
    }


def summary(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Median and p90 of each stage, per pass and language group."""
    out: list[dict[str, object]] = []
    keys = sorted({(str(r["pass"]), str(r["group"])) for r in rows})
    for pass_name, group in keys:
        chosen = [r for r in rows if r["pass"] == pass_name and r["group"] == group]
        line: dict[str, object] = {"pass": pass_name, "group": group, "n": len(chosen)}
        for stage in REPORTED:
            values = sorted(float(r[stage]) for r in chosen)  # type: ignore[arg-type]
            p90 = values[max(0, round(0.9 * len(values)) - 1)]
            line[stage] = {"median": round(statistics.median(values)), "p90": round(p90)}
        out.append(line)
    return out


def run_probe(service: Service, questions: list[dict[str, str]]) -> list[dict[str, object]]:
    """Answer every question twice, logging each timing and the summaries."""
    rows: list[dict[str, object]] = []
    for pass_name in ("first", "repeat"):
        for item in questions:
            timings = time_question(service, item["question"])
            row: dict[str, object] = {
                "pass": pass_name,
                "id": item["id"],
                "language": item["language"],
                "group": GROUPS.get(item["language"], item["language"]),
                **{k: round(v) for k, v in timings.items()},
            }
            rows.append(row)
            log.info("probe: %s", json.dumps(row))
    for line in summary(rows):
        log.info("probe summary: %s", json.dumps(line))
    return rows


def start_probe(service: Service, path: Path) -> threading.Thread | None:
    """Run the probe in a background thread, so the page keeps answering meanwhile."""
    if not service.ready:
        log.warning("probe skipped: the service is not ready (%s)", service.error)
        return None
    questions = load_questions(path)
    log.info("probe: %d questions from %s, two passes", len(questions), path)
    thread = threading.Thread(target=run_probe, args=(service, questions), daemon=True)
    thread.start()
    return thread
