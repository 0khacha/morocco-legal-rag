"""Human review of the Darija lexicon through a spreadsheet (``mlrag lexicon-import``).

The review sheet is a CSV with one row per term: ``id | darija | msa | fr |
example_question | ai_note | my_decision | my_fix``. ``id`` is ``L`` + the entry's 1-based
position in the lexicon file when the sheet was exported; it is checked against ``darija``
so that a sheet older than the file is refused rather than applied to the wrong terms.

``my_decision``:

- ``ok``: the entry becomes ``reviewed``.
- ``fix``: ``my_fix`` is applied, then the entry becomes ``reviewed``. ``my_fix`` is either a
  new MSA term, or ``field=value`` pairs separated by ``;`` (fields ``darija``, ``msa``,
  ``fr``), e.g. ``msa=الأجير; fr=salarié``.
- ``delete``: the entry is removed.
- empty: the entry is left as it is.

The lexicon file is edited line by line, so its comments and sections stay as they are.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from morocco_legal_rag.lang.darija import Lexicon, LexiconEntry

COLUMNS = ["id", "darija", "msa", "fr", "example_question", "ai_note", "my_decision", "my_fix"]
DECISIONS = {"ok", "fix", "delete", ""}
FIX_FIELDS = ("darija", "msa", "fr")
_ENTRY_LINE = re.compile(r'^  - \{darija: ("(?:[^"\\]|\\.)*")')


class ReviewSheetError(ValueError):
    """The review sheet cannot be applied (nothing is written)."""


@dataclass(frozen=True)
class Change:
    """One decision applied to one lexicon entry."""

    id: str
    decision: str  # ok | fix | delete
    before: LexiconEntry
    after: LexiconEntry | None  # None when deleted


@dataclass
class ImportPlan:
    """Everything an import would change, and the lexicon text it would write."""

    changes: list[Change] = field(default_factory=list)
    unchanged: int = 0
    text: str = ""

    def count(self, decision: str) -> int:
        """Changes with this decision."""
        return sum(1 for c in self.changes if c.decision == decision)


def entry_id(position: int) -> str:
    """The sheet id of the entry at 0-based ``position`` in the lexicon file."""
    return f"L{position + 1:03d}"


def read_sheet(path: Path) -> list[dict[str, str]]:
    """The sheet's rows. Accepts the comma or semicolon Excel uses, with or without BOM."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        msg = (
            f"{path} is not UTF-8: save it from Excel as 'CSV UTF-8 (comma delimited)', "
            "not plain 'CSV', which loses the Arabic"
        )
        raise ReviewSheetError(msg) from error
    first = text.splitlines()[0] if text else ""
    delimiter = ";" if first.count(";") > first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    missing = [
        c for c in ("id", "darija", "my_decision", "my_fix") if c not in (reader.fieldnames or [])
    ]
    if missing:
        msg = f"{path}: missing columns {', '.join(missing)} (expected {' | '.join(COLUMNS)})"
        raise ReviewSheetError(msg)
    return [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]


def parse_fix(fix: str) -> dict[str, str]:
    """``my_fix`` as field updates: a bare term is the MSA, else ``field=value; ...``."""
    if "=" not in fix:
        return {"msa": fix}
    updates: dict[str, str] = {}
    for part in fix.split(";"):
        if not part.strip():
            continue
        key, sep, value = part.partition("=")
        key, value = key.strip().lower(), value.strip()
        if not sep or key not in FIX_FIELDS or not value:
            msg = f"bad fix {part.strip()!r}: use field=value with a field among {FIX_FIELDS}"
            raise ReviewSheetError(msg)
        updates[key] = value
    return updates


def render_entry(entry: LexiconEntry) -> str:
    """One lexicon line in the file's flow style."""
    fields = (
        f"darija: {json.dumps(entry.darija, ensure_ascii=False)}, "
        f"msa: {json.dumps(entry.msa, ensure_ascii=False)}, "
        f"fr: {json.dumps(entry.fr, ensure_ascii=False)}, status: {entry.status}"
    )
    if entry.review_note:
        fields += f", review_note: {json.dumps(entry.review_note, ensure_ascii=False)}"
    if entry.arabizi:
        variants = ", ".join(json.dumps(v, ensure_ascii=False) for v in entry.arabizi)
        fields += f", arabizi: [{variants}], arabizi_status: {entry.arabizi_status}"
    return "  - {" + fields + "}"


def plan_import(lexicon_path: Path, rows: list[dict[str, str]]) -> ImportPlan:
    """Check every row against the lexicon and build the new file text (nothing written)."""
    lexicon = Lexicon.load(lexicon_path)
    by_id = {entry_id(i): e for i, e in enumerate(lexicon.entries)}
    plan = ImportPlan()
    replace: dict[str, str | None] = {}  # darija -> new line (None: delete)
    seen: set[str] = set()
    errors: list[str] = []
    for number, row in enumerate(rows, start=2):  # line 1 is the header
        rid, decision = row.get("id", ""), row.get("my_decision", "").lower()
        where = f"row {number} ({rid or 'no id'})"
        if decision not in DECISIONS:
            errors.append(f"{where}: my_decision {decision!r} is not ok, fix, delete or empty")
            continue
        entry = by_id.get(rid)
        if entry is None or entry.darija != row.get("darija"):
            errors.append(
                f"{where}: id and darija do not match the lexicon "
                f"(the sheet is older than {lexicon_path}; export it again)"
            )
            continue
        if rid in seen:
            errors.append(f"{where}: {rid} appears twice")
            continue
        seen.add(rid)
        if not decision:
            plan.unchanged += 1
            continue
        if decision == "delete":
            plan.changes.append(Change(rid, decision, entry, None))
            replace[entry.darija] = None
            continue
        updates: dict[str, object] = {"status": "reviewed"}
        if decision == "fix":
            if not row.get("my_fix"):
                errors.append(f"{where}: decision fix needs my_fix")
                continue
            try:
                fixes = parse_fix(row["my_fix"])
            except ReviewSheetError as error:
                errors.append(f"{where}: {error}")
                continue
            changed = [f"{k} {getattr(entry, k)} -> {v}" for k, v in fixes.items()]
            updates |= fixes | {"review_note": "Human fix: " + "; ".join(changed) + "."}
        after = entry.model_copy(update=updates)
        plan.changes.append(Change(rid, decision, entry, after))
        replace[entry.darija] = render_entry(after)
    if errors:
        raise ReviewSheetError("\n".join(errors))

    lines = lexicon_path.read_text(encoding="utf-8").split("\n")
    out: list[str] = []
    for line in lines:
        m = _ENTRY_LINE.match(line)
        key = json.loads(m[1]) if m else None
        if key is not None and key in replace:
            new = replace.pop(key)
            if new is not None:
                out.append(new)
            continue
        out.append(line)
    if replace:
        msg = f"lines not found in {lexicon_path}: {', '.join(replace)}"
        raise ReviewSheetError(msg)
    plan.text = "\n".join(out)
    try:
        Lexicon.model_validate(yaml.safe_load(plan.text))
    except ValueError as error:
        msg = f"the result would not be a valid lexicon: {error}"
        raise ReviewSheetError(msg) from error
    darijas = [e["darija"] for e in yaml.safe_load(plan.text)["entries"]]
    if len(set(darijas)) != len(darijas):
        msg = "the result would have the same Darija term twice (check the darija= fixes)"
        raise ReviewSheetError(msg)
    return plan


def summary(plan: ImportPlan) -> list[str]:
    """The plan as lines to show before writing."""
    lines = [
        f"{plan.count('ok')} ok -> reviewed, {plan.count('fix')} fixed -> reviewed, "
        f"{plan.count('delete')} deleted, {plan.unchanged} left as they are",
    ]
    for c in plan.changes:
        if c.decision == "delete":
            lines.append(f"  delete {c.id} {c.before.darija} ({c.before.msa})")
        elif c.decision == "fix" and c.after is not None:
            diffs = [
                f"{k}: {getattr(c.before, k)} -> {getattr(c.after, k)}"
                for k in FIX_FIELDS
                if getattr(c.before, k) != getattr(c.after, k)
            ]
            lines.append(f"  fix    {c.id} {c.before.darija}: {'; '.join(diffs)}")
        else:
            lines.append(f"  ok     {c.id} {c.before.darija} -> {c.before.msa}")
    return lines


def write_plan(plan: ImportPlan, lexicon_path: Path) -> None:
    """Write the new lexicon (via a temporary file, so a failure leaves the old one)."""
    tmp = lexicon_path.with_suffix(".yaml.tmp")
    tmp.write_text(plan.text, encoding="utf-8", newline="\n")
    tmp.replace(lexicon_path)
