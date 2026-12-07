"""Running the judge over saved answers, its report, and the blind calibration sheet.

``judge_items`` judges every item and keeps the failures (a failed verdict is reported, not
retried forever). ``write_judge_report`` writes the verdicts (JSON) and a summary per system
(Markdown). ``export_calibration`` draws answers for a human to label blind: a CSV without
the system or the judge's verdict, and a separate key file to score the agreement later.
"""

from __future__ import annotations

import csv
import json
import random
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from morocco_legal_rag.evaluation.judge import ChatJudge, JudgeItem, JudgeUnavailableError


def judge_items(
    items: Iterable[JudgeItem],
    judge: ChatJudge,
    progress: Callable[[int, int], None] | None = None,
) -> list[dict[str, Any]]:
    """A result per item: the item, and its verdict or the error."""
    todo = list(items)
    results = []
    for index, item in enumerate(todo, start=1):
        result: dict[str, Any] = {
            "id": item.id,
            "system": item.system,
            "question": item.question,
            "language": item.language,
            "key_facts": item.key_facts,
            "answer": item.answer,
            **item.meta,
        }
        try:
            result["verdict"] = judge.judge(item)
        except JudgeUnavailableError as error:
            result["error"] = str(error)
        results.append(result)
        if progress:
            progress(index, len(todo))
    return results


def _share(values: list[bool]) -> str:
    return f"{sum(values)}/{len(values)} ({sum(values) / len(values):.0%})" if values else "-"


def summary(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per system: verdict counts."""
    out: dict[str, dict[str, Any]] = {}
    for system in sorted({r["system"] for r in results}):
        rows = [r for r in results if r["system"] == system]
        judged = [r for r in rows if "verdict" in r]
        with_facts = [r for r in judged if r["key_facts"]]
        out[system] = {
            "answers": len(rows),
            "judged": len(judged),
            "failed": len(rows) - len(judged),
            "faithful": [r["verdict"]["faithful"] for r in judged],
            "complete": [r["verdict"]["complete"] for r in with_facts],
            "language_ok": [r["verdict"]["language_ok"] for r in judged],
            "computed_amount": [r["verdict"]["computed_amount"] for r in judged],
            "faithful_correct": [
                r["verdict"]["faithful"] for r in judged if r.get("outcome") == "correct"
            ],
            "faithful_wrong": [
                r["verdict"]["faithful"] for r in judged if r.get("outcome") == "wrong"
            ],
        }
    return out


def write_judge_report(
    results: list[dict[str, Any]], out: Path, *, judge_name: str, usage: str, note: str = ""
) -> tuple[Path, Path]:
    """Write ``out`` (JSON, every verdict) and its Markdown summary next to it.

    ``note`` (e.g. that the run is partial) is stored in the JSON and shown under the title.
    """
    created = datetime.now(UTC).isoformat(timespec="seconds")
    js = out.with_suffix(".json")
    md = out.with_suffix(".md")
    js.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {"created_at": created, "judge": judge_name, "usage": usage}
    if note:
        payload["note"] = note
    payload["items"] = results
    js.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    s = summary(results)
    lines = [
        "# Answer judge",
        "",
        f"{created}. Judge `{judge_name}`; {usage}. **Not calibrated yet**: trust these "
        "verdicts only after the agreement with human labels (judge_calibration.csv).",
        "",
        *([f"**{note}**", ""] if note else []),
        "Faithful: every paragraph supported by its own quotes. Complete: every golden key "
        "fact stated (answers with key facts only). Wrong-answer rows: answers citing no "
        "expected article.",
        "",
        "| System | Answers judged | Faithful | Complete | Language ok | Computed amount "
        "| Faithful, correct answers | Faithful, wrong answers |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for system, v in s.items():
        failed = f" ({v['failed']} failed)" if v["failed"] else ""
        lines.append(
            f"| {system} | {v['judged']}{failed} | {_share(v['faithful'])} | "
            f"{_share(v['complete'])} | {_share(v['language_ok'])} | "
            f"{_share(v['computed_amount'])} | {_share(v['faithful_correct'])} | "
            f"{_share(v['faithful_wrong'])} |"
        )
    lines += ["", "## Unfaithful answers", ""]
    for r in results:
        verdict = r.get("verdict")
        if verdict and not verdict["faithful"]:
            claims = "; ".join(u for p in verdict["paragraphs"] for u in p["unsupported"])
            lines.append(f"- `{r['id']}`: {claims or verdict['reasons']}")
    failures = [r for r in results if "error" in r]
    if failures:
        lines += ["", "## Not judged", ""]
        lines += [f"- `{r['id']}`: {r['error']}" for r in failures]
    md.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return md, js


def render_answer(answer: dict[str, Any]) -> str:
    """An answer as plain text for the calibration sheet: paragraphs, each with its quotes."""
    blocks = []
    for n, paragraph in enumerate(answer["paragraphs"], start=1):
        quotes = "\n".join(
            f'   Quote ({c["chunk_id"]}): "{c["quote"]}"' for c in paragraph["citations"]
        )
        blocks.append(f"[{n}] {paragraph['text']}\n{quotes}")
    return "\n\n".join(blocks)


def export_calibration(
    results: list[dict[str, Any]],
    out: Path,
    *,
    size: int = 30,
    must: Iterable[str] = (),
    known: Iterable[str] = (),
    exclude: Iterable[str] = (),
    min_unfaithful: int = 3,
    seed: int = 2026,
) -> tuple[Path, list[dict[str, Any]]]:
    """Draw ``size`` judged answers for blind human labels; write the CSV and its key file.

    The draw keeps the items in ``must`` and ``known``, at least ``min_unfaithful`` answers
    the judge marked unfaithful (all of them if fewer), and fills the rest at random,
    balanced across systems. Items in ``exclude`` (answers the judge prompt was tuned on) are
    never drawn. ``known`` items are cases whose verdict was already known when the prompt was
    written: they are labelled like the others but flagged ``known_case`` in the key, so the
    agreement report scores them apart, and they do not count towards ``min_unfaithful``.
    The CSV has no system and no verdict; ``<out>.key.json`` maps each row number to them.

    Raises:
        ValueError: When an item of ``must`` or ``known`` was not judged, or one of ``must``
            is excluded.
    """
    judged = [r for r in results if "verdict" in r]
    by_id = {r["id"]: r for r in judged}
    must, known, excluded = list(must), list(known), set(exclude)
    missing = [i for i in must + known if i not in by_id]
    if missing:
        msg = f"not judged: {', '.join(missing)}"
        raise ValueError(msg)
    clash = [i for i in must if i in excluded]
    if clash:
        msg = f"both required and excluded: {', '.join(clash)}"
        raise ValueError(msg)
    rng = random.Random(seed)
    chosen = [by_id[i] for i in must]
    drawable = [r for r in judged if r["id"] not in excluded and r["id"] not in known]
    unfaithful = [r for r in drawable if not r["verdict"]["faithful"] and r not in chosen]
    rng.shuffle(unfaithful)
    need = max(0, min_unfaithful - sum(not r["verdict"]["faithful"] for r in chosen))
    chosen += unfaithful[:need]
    chosen += [by_id[i] for i in known]
    rest = [r for r in drawable if r not in chosen]
    systems = sorted({r["system"] for r in rest})
    pools = {s: [r for r in rest if r["system"] == s] for s in systems}
    for pool in pools.values():
        rng.shuffle(pool)
    while len(chosen) < size and any(pools.values()):
        for system in systems:
            if pools[system] and len(chosen) < size:
                chosen.append(pools[system].pop())
    rng.shuffle(chosen)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as handle:  # BOM: Excel reads UTF-8
        writer = csv.writer(handle)
        writer.writerow(
            [
                "row",
                "question",
                "answer_language",
                "key_facts",
                "answer",
                "faithful (yes/no)",
                "complete (yes/no)",
                "notes",
            ]
        )
        for n, r in enumerate(chosen, start=1):
            facts = "\n".join(f"{i}. {f}" for i, f in enumerate(r["key_facts"], start=1))
            writer.writerow(
                [
                    n,
                    r["question"],
                    r["language"],
                    facts or "(none)",
                    render_answer(r["answer"]),
                    "",
                    "",
                    "",
                ]
            )
    key = [
        {
            "row": n,
            "id": r["id"],
            "system": r["system"],
            "known_case": r["id"] in known,
            "verdict": r["verdict"],
        }
        for n, r in enumerate(chosen, start=1)
    ]
    key_path = out.with_suffix(".key.json")
    key_path.write_text(
        json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    return key_path, chosen


LABELS = ("faithful", "complete")
_COLUMNS = {"faithful": "faithful (yes/no)", "complete": "complete (yes/no)"}


def cohen_kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    """Cohen's kappa of two raters' yes/no labels (None when chance agreement is 1)."""
    n = len(pairs)
    if not n:
        return None
    observed = sum(a == b for a, b in pairs) / n
    yes_a = sum(a for a, _ in pairs) / n
    yes_b = sum(b for _, b in pairs) / n
    expected = yes_a * yes_b + (1 - yes_a) * (1 - yes_b)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def _yes_no(value: str, row: str, column: str) -> bool:
    v = value.strip().lower()
    if v not in ("yes", "no"):
        msg = f"row {row}: {column} is {value!r}, not yes or no"
        raise ValueError(msg)
    return v == "yes"


def calibration_agreement(
    labelled: Path, key_path: Path, *, verdicts: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Labels against the judge's verdicts, per label: pairs, agreement, kappa, confusion.

    Rows flagged ``known_case`` in the key are kept apart (``known``), not counted.
    ``verdicts`` (by id) replaces the verdicts stored in the key, e.g. a later prompt version.

    Raises:
        ValueError: When a row is unlabelled or the CSV and the key do not match.
    """
    rows = {r["row"]: r for r in csv.DictReader(labelled.open(encoding="utf-8-sig"))}
    key = json.loads(key_path.read_text(encoding="utf-8"))
    if set(rows) != {str(k["row"]) for k in key}:
        msg = "the labelled CSV and the key file have different rows"
        raise ValueError(msg)
    if verdicts is not None:
        missing = [k["id"] for k in key if k["id"] not in verdicts]
        if missing:
            msg = f"no verdict for: {', '.join(missing)}"
            raise ValueError(msg)
        key = [{**k, "verdict": verdicts[k["id"]]} for k in key]
    counted: list[dict[str, Any]] = []
    known: list[dict[str, Any]] = []
    for k in key:
        r = rows[str(k["row"])]
        entry = {
            "row": k["row"],
            "id": k["id"],
            "system": k["system"],
            "notes": r.get("notes", ""),
            "verdict": k["verdict"],
            **{lab: _yes_no(r[_COLUMNS[lab]], r["row"], _COLUMNS[lab]) for lab in LABELS},
        }
        (known if k.get("known_case") else counted).append(entry)
    out: dict[str, Any] = {"counted": counted, "known": known, "labels": {}}
    for lab in LABELS:
        pairs = [(e[lab], bool(e["verdict"][lab])) for e in counted]
        out["labels"][lab] = {
            "n": len(pairs),
            "agreement": sum(a == b for a, b in pairs) / len(pairs) if pairs else None,
            "kappa": cohen_kappa(pairs),
            # confusion[annotator][judge]
            "confusion": {
                a: {j: sum(p == (a, j) for p in pairs) for j in (True, False)}
                for a in (True, False)
            },
            "disagreements": [e for e in counted if e[lab] != bool(e["verdict"][lab])],
        }
    return out


def _judge_reason(verdict: dict[str, Any], label: str) -> str:
    if label == "faithful":
        claims = "; ".join(u for p in verdict["paragraphs"] for u in p["unsupported"])
        return claims or str(verdict.get("reasons", ""))
    missing = [str(f["index"]) for f in verdict["key_facts"] if not f["covered"]]
    facts = f"key facts not covered: {', '.join(missing)}. " if missing else ""
    return facts + str(verdict.get("reasons", ""))


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", r"\|") or "-"


def write_calibration_report(
    result: dict[str, Any], out: Path, *, title: str, annotator: str, judge: str
) -> Path:
    """The agreement report (Markdown): figures, confusion tables, every disagreement."""
    yn = {True: "yes", False: "no"}
    n = len(result["counted"])
    lines = [
        f"# {title}",
        "",
        f"Annotator: {annotator}. Judge: {judge}. {n} counted rows"
        + (f"; {len(result['known'])} known case(s) reported apart." if result["known"] else "."),
        "",
        "| Label | Rows | Agreement | Cohen's kappa |",
        "|---|---|---|---|",
    ]
    for lab in LABELS:
        s = result["labels"][lab]
        kappa = "undefined" if s["kappa"] is None else f"{s['kappa']:.2f}"
        agree = sum(s["confusion"][x][x] for x in (True, False))
        lines.append(f"| {lab} | {s['n']} | {agree}/{s['n']} ({s['agreement']:.0%}) | {kappa} |")
    for lab in LABELS:
        c = result["labels"][lab]["confusion"]
        lines += [
            "",
            f"## {lab.capitalize()}: confusion",
            "",
            r"| Annotator \ Judge | yes | no |",
            "|---|---|---|",
            f"| yes | {c[True][True]} | {c[True][False]} |",
            f"| no | {c[False][True]} | {c[False][False]} |",
        ]
    for lab in LABELS:
        dis = result["labels"][lab]["disagreements"]
        lines += ["", f"## {lab.capitalize()}: disagreements ({len(dis)})", ""]
        if dis:
            lines += ["| Row | Answer | Annotator | Judge | Annotator's reason | Judge's reason |"]
            lines += ["|---|---|---|---|---|---|"]
        for e in dis:
            lines.append(
                f"| {e['row']} | `{e['id']}` | {yn[e[lab]]} | {yn[bool(e['verdict'][lab])]} | "
                f"{_cell(e['notes'])} | {_cell(_judge_reason(e['verdict'], lab))} |"
            )
    if result["known"]:
        lines += ["", "## Known case (not counted)", ""]
        head = "| Row | Answer | Label | Annotator | Judge | Annotator's reason | Judge's reason |"
        lines += [head]
        lines += ["|---|---|---|---|---|---|---|"]
        for e in result["known"]:
            for lab in LABELS:
                lines.append(
                    f"| {e['row']} | `{e['id']}` | {lab} | {yn[e[lab]]} | "
                    f"{yn[bool(e['verdict'][lab])]} | {_cell(e['notes'])} | "
                    f"{_cell(_judge_reason(e['verdict'], lab))} |"
                )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return out
