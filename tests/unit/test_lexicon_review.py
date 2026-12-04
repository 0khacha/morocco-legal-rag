from __future__ import annotations

import csv
from pathlib import Path

import pytest
from typer.testing import CliRunner

from morocco_legal_rag.cli import app
from morocco_legal_rag.lang.darija import Lexicon
from morocco_legal_rag.lang.lexicon_review import (
    COLUMNS,
    ReviewSheetError,
    parse_fix,
    plan_import,
    read_sheet,
    summary,
    write_plan,
)

pytestmark = pytest.mark.unit

LEXICON = """# A comment that must survive.
schema_version: 1
entries:
  # Question words
  - {darija: "شحال", msa: "كم", fr: "combien", status: ai-reviewed}
  - {darija: "واش", msa: "هل", fr: "est-ce que", status: ai-reviewed}

  # Work
  - {darija: "الشاف", msa: "الرئيس المباشر", fr: "chef", status: ai-reviewed}
  - {darija: "السكور", msa: "الضمان الاجتماعي", fr: "CNSS", status: needs-human}
  - {darija: "الخدمة", msa: "الشغل", fr: "travail", status: reviewed}
"""


def lexicon_file(tmp_path: Path) -> Path:
    path = tmp_path / "darija_msa.yaml"
    path.write_text(LEXICON, encoding="utf-8")
    return path


def sheet(tmp_path: Path, rows: list[list[str]], delimiter: str = ",") -> Path:
    path = tmp_path / "review.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter)
        writer.writerow(COLUMNS)
        writer.writerows(rows)
    return path


def row(rid: str, darija: str, decision: str = "", fix: str = "") -> list[str]:
    return [rid, darija, "", "", "مثال", "ai-reviewed: no change", decision, fix]


def test_ok_fix_delete_and_empty(tmp_path: Path) -> None:
    lex = lexicon_file(tmp_path)
    rows = [
        row("L001", "شحال", "OK"),
        row("L002", "واش"),
        row("L003", "الشاف", "fix", "msa=المسؤول المباشر; fr=supérieur hiérarchique"),
        row("L004", "السكور", "delete"),
    ]
    plan = plan_import(lex, read_sheet(sheet(tmp_path, rows)))
    assert (plan.count("ok"), plan.count("fix"), plan.count("delete"), plan.unchanged) == (
        1,
        1,
        1,
        1,
    )
    lines = summary(plan)
    assert lines[0] == "1 ok -> reviewed, 1 fixed -> reviewed, 1 deleted, 1 left as they are"
    assert "  fix    L003 الشاف: msa: الرئيس المباشر -> المسؤول المباشر; fr: chef -> " in lines[2]

    assert lex.read_text(encoding="utf-8") == LEXICON  # nothing written yet
    write_plan(plan, lex)
    text = lex.read_text(encoding="utf-8")
    assert "# A comment that must survive." in text and "  # Work" in text
    assert "السكور" not in text
    entries = {e.darija: e for e in Lexicon.load(lex).entries}
    assert entries["شحال"].status == "reviewed"
    assert entries["واش"].status == "ai-reviewed"
    assert entries["الشاف"].msa == "المسؤول المباشر"
    assert entries["الشاف"].status == "reviewed"
    assert entries["الشاف"].review_note == (
        "Human fix: msa الرئيس المباشر -> المسؤول المباشر; fr chef -> supérieur hiérarchique."
    )


def test_semicolon_sheet_from_excel(tmp_path: Path) -> None:
    lex = lexicon_file(tmp_path)
    path = sheet(tmp_path, [row("L001", "شحال", "ok")], delimiter=";")
    assert plan_import(lex, read_sheet(path)).count("ok") == 1


def test_a_bare_fix_is_the_msa() -> None:
    assert parse_fix("المسؤول") == {"msa": "المسؤول"}
    assert parse_fix("darija=الشيف;") == {"darija": "الشيف"}
    with pytest.raises(ReviewSheetError, match="bad fix"):
        parse_fix("status=reviewed")


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([row("L001", "واش", "ok")], "older than"),
        ([row("L009", "شحال", "ok")], "older than"),
        ([row("L001", "شحال", "maybe")], "is not ok, fix, delete or empty"),
        ([row("L003", "الشاف", "fix")], "needs my_fix"),
        ([row("L001", "شحال", "ok"), row("L001", "شحال", "ok")], "appears twice"),
        ([row("L003", "الشاف", "fix", "darija=شحال")], "same Darija term twice"),
    ],
)
def test_bad_sheets_write_nothing(tmp_path: Path, rows: list[list[str]], message: str) -> None:
    lex = lexicon_file(tmp_path)
    with pytest.raises(ReviewSheetError, match=message):
        plan_import(lex, read_sheet(sheet(tmp_path, rows)))
    assert lex.read_text(encoding="utf-8") == LEXICON


def test_a_sheet_saved_as_plain_csv_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "review.csv"
    path.write_bytes(",".join(COLUMNS).encode() + b"\r\nL001,\xe4\xf1,,,,,ok,\r\n")
    with pytest.raises(ReviewSheetError, match="CSV UTF-8"):
        read_sheet(path)


def test_cli_shows_the_changes_and_asks(tmp_path: Path) -> None:
    lex = lexicon_file(tmp_path)
    path = sheet(tmp_path, [row("L001", "شحال", "ok"), row("L004", "السكور", "delete")])
    runner = CliRunner()
    args = ["lexicon-import", str(path), "--lexicon", str(lex)]

    result = runner.invoke(app, [*args, "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "1 ok -> reviewed, 0 fixed -> reviewed, 1 deleted" in result.output
    assert "dry run: nothing written" in result.output

    result = runner.invoke(app, args, input="n\n")
    assert result.exit_code == 1
    assert lex.read_text(encoding="utf-8") == LEXICON

    result = runner.invoke(app, args, input="y\n")
    assert result.exit_code == 0, result.output
    assert "السكور" not in lex.read_text(encoding="utf-8")

    bad = sheet(tmp_path, [row("L001", "واش", "ok")])
    result = runner.invoke(app, ["lexicon-import", str(bad), "--lexicon", str(lex)])
    assert result.exit_code == 1
    assert "nothing written" in result.output
