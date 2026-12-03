"""Grid search of a two-signal refusal rule, evaluated on held-out questions.

    uv run python scripts/analysis/two_signal_refusal.py ROWS.jsonl COSINES.json

Rule: refuse when the top rerank score < t1 AND (top-1 dense cosine < t2 OR the top-1 BM25
and dense articles differ). Baseline: the rerank score alone (< t1). Each rule picks the
thresholds with the lowest false-refusal rate among those keeping correct refusals at 90% or
more, on training questions, and is scored on the held-out ones: leave-one-out and repeated
stratified 50/50 splits (27 no-answer questions overfit easily). Results are in
RECOMMENDATIONS.md.
"""

from __future__ import annotations

import json
import random
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

T1 = (0.005, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5)
T2 = tuple(round(0.30 + 0.02 * i, 2) for i in range(31))
MIN_CORRECT_REFUSAL = 0.90
SPLITS = 200


@dataclass(frozen=True)
class Question:
    """What the rules see of one evaluated golden question."""

    answerable: bool
    looked_up: bool
    top: float
    cosine: float
    agree: bool
    always_refused: bool  # scope check or generation, whatever the thresholds


Thresholds = tuple[float, float | None]


def load(rows_path: Path, cosines_path: Path) -> list[Question]:
    """The evaluation rows of a run, with the dense cosines."""
    cosines = json.loads(cosines_path.read_text(encoding="utf-8"))
    rows = {}
    for line in rows_path.read_text(encoding="utf-8").splitlines()[1:]:
        row = json.loads(line)
        rows[row["id"]] = row
    questions = []
    for row in rows.values():
        bm25, dense = row["articles"]["bm25"], row["articles"]["dense"]
        questions.append(
            Question(
                answerable=row["type"] != "no_answer",
                looked_up=row["looked_up"],
                top=row["top_score"] if row["top_score"] is not None else -1.0,
                cosine=cosines[row["id"]],
                agree=bool(bm25 and dense and bm25[0] == dense[0]),
                always_refused=bool(row["scope_blocks"] or row["generation_refused"]),
            )
        )
    return questions


def refuses(q: Question, thresholds: Thresholds) -> bool:
    """Whether the rule refuses the question."""
    t1, t2 = thresholds
    if q.always_refused:
        return True
    if q.looked_up:
        return False
    if t2 is None:
        return q.top < t1
    return q.top < t1 and (q.cosine < t2 or not q.agree)


def rates(questions: list[Question], thresholds: Thresholds) -> tuple[float, float]:
    """(correct refusal, false refusal)."""
    no_answer = [q for q in questions if not q.answerable]
    answerable = [q for q in questions if q.answerable]
    correct = sum(refuses(q, thresholds) for q in no_answer) / len(no_answer)
    false = sum(refuses(q, thresholds) for q in answerable) / len(answerable)
    return correct, false


def fit(questions: list[Question], two_signals: bool) -> Thresholds | None:
    """The thresholds with the lowest false refusals at 90% correct refusals or more."""
    best: tuple[float, float, Thresholds] | None = None
    for t1 in T1:
        for t2 in T2 if two_signals else (None,):
            correct, false = rates(questions, (t1, t2))
            if correct < MIN_CORRECT_REFUSAL:
                continue
            if best is None or (false, -correct) < (best[0], -best[1]):
                best = (false, correct, (t1, t2))
    return best[2] if best else None


def report(questions: list[Question], two_signals: bool) -> str:
    """Fit on all, leave-one-out and 50/50 results of one rule."""
    full = fit(questions, two_signals)
    assert full is not None
    full_correct, full_false = rates(questions, full)
    held: list[tuple[Question, bool]] = []
    for i, q in enumerate(questions):
        thresholds = fit(questions[:i] + questions[i + 1 :], two_signals)
        assert thresholds is not None
        held.append((q, refuses(q, thresholds)))
    loo_correct = statistics.mean(r for q, r in held if not q.answerable)
    loo_false = statistics.mean(r for q, r in held if q.answerable)
    rng = random.Random(7)
    no_answer = [q for q in questions if not q.answerable]
    answerable = [q for q in questions if q.answerable]
    split_correct, split_false = [], []
    for _ in range(SPLITS):
        rng.shuffle(no_answer)
        rng.shuffle(answerable)
        half_n, half_a = len(no_answer) // 2, len(answerable) // 2
        thresholds = fit(no_answer[:half_n] + answerable[:half_a], two_signals)
        if thresholds is None:
            continue
        correct, false = rates(no_answer[half_n:] + answerable[half_a:], thresholds)
        split_correct.append(correct)
        split_false.append(false)
    name = "two signals" if two_signals else "rerank only"
    return (
        f"{name:12} fit on all {full}: CR {full_correct:.0%} FR {full_false:.0%} | "
        f"LOO: CR {loo_correct:.0%} FR {loo_false:.0%} | "
        f"50/50 x{len(split_correct)}: CR {statistics.mean(split_correct):.0%} "
        f"(min {min(split_correct):.0%}) FR {statistics.mean(split_false):.0%} "
        f"(sd {statistics.pstdev(split_false):.1%})"
    )


if __name__ == "__main__":
    data = load(Path(sys.argv[1]), Path(sys.argv[2]))
    for two in (False, True):
        print(report(data, two))
