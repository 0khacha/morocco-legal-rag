from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from morocco_legal_rag.cli import app
from morocco_legal_rag.evaluation.rewrite_eval import (
    RewriteGold,
    RewritePair,
    check_pair,
    numbers,
    term_present,
)

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3ndi 17 3am w bghit ntzewej", {"17"}),  # "3am" is a word, not 3
        ("sa3at 3lach ch7al", set()),
        ("ثلاثة أيام و٨ ساعات", {"3", "8"}),
        ("مدة ٤٤ ساعة", {"44"}),
        ("6000 dh, 2,5 jours, 17h", {"6000", "2.5", "17"}),
        ("أربعة عشر أسبوعا", {"4", "10"}),  # compound words are not parsed: use digits
        ("juj simanat", {"2"}),
        ("هل يجوز للمشغل فصل الأجير", set()),
    ],
)
def test_numbers(text: str, expected: set[str]) -> None:
    assert numbers(text) == expected


def pair(reference: str, key_terms: list[str] | None = None, question: str = "q") -> RewritePair:
    return RewritePair(
        id="r001",
        language="arabizi",
        question=question,
        msa_reference=reference,
        key_terms=key_terms or [],
    )


def test_a_faithful_rewrite_passes() -> None:
    p = pair("هل يجوز للمشغل فصل الأجير دون مبرر مقبول؟", ["المشغل", "مبرر مقبول"])
    result = check_pair(p, "هل يحق للمشغل أن يفصل الأجير دون مبرر مقبول؟")
    assert result.passed, result.reasons()


def test_missing_terms_and_numbers_and_added_numbers_fail() -> None:
    p = pair(
        "كم مدة إجازة الولادة لأجيرة اشتغلت 6 أشهر؟",
        ["إجازة الولادة"],
        question="mrati khdmat 6 chhour, ch7al conge?",
    )
    result = check_pair(p, "كم مدة العطلة لأجيرة اشتغلت 8 أشهر؟")
    assert not result.passed
    assert result.missing_terms == ["إجازة الولادة"]
    assert result.missing_numbers == ["6"]
    assert result.added_numbers == ["8"]
    assert result.reasons() == [
        "missing key terms: إجازة الولادة",
        "missing numbers: 6",
        "added numbers: 8",
    ]
    # A number from the question is not "added" even if the reference left it out.
    assert (
        check_pair(pair("كم مدة الإجازة؟", question="6 chhour"), "كم مدة الإجازة 6؟").added_numbers
        == []
    )


def test_without_key_terms_most_reference_words_must_be_kept() -> None:
    p = pair("هل يجوز للمشغل فصل الأجير دون مبرر مقبول")
    assert check_pair(p, "هل يجوز للمشغل فصل الأجير دون مبرر").passed
    assert not check_pair(p, "ما حقوق العامل").passed
    assert check_pair(p, None).reasons() == ["no rewrite (the question was searched as typed)"]


def test_terms_ignore_arabic_prefixes() -> None:
    assert term_present("المشغل", "هل يحق للمشغل")
    assert term_present("مبرر مقبول", "بدون مبرر مقبول")
    assert not term_present("مبرر مقبول", "بدون سبب")


def test_committed_rewrite_gold_has_30_darija_and_arabizi_slots() -> None:
    gold = RewriteGold.load(REPO / "data" / "eval" / "rewrite_gold.yaml")
    assert len(gold.pairs) == 30
    assert {p.language for p in gold.pairs} == {"darija", "arabizi"}
    assert len({p.id for p in gold.pairs}) == 30


def test_cli_reports_the_pass_rate_and_failures(tmp_path: Path) -> None:
    gold = tmp_path / "gold.yaml"
    gold.write_text(
        yaml.safe_dump(
            {
                "schema_version": 1,
                "pairs": [
                    {
                        "id": "r001",
                        "language": "darija",
                        "question": "شحال ديال السوايع فالسيمانة؟",
                        "msa_reference": "كم عدد ساعات العمل في 1 أسبوع؟",
                    },
                    {"id": "r002", "language": "darija", "question": "واش؟"},
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    result = CliRunner().invoke(app, ["eval-rewrite", "--gold", str(gold), "--rewriter", "mock"])
    assert result.exit_code == 0, result.output
    assert "1 of 2 pairs have a reference" in result.output
    assert "pass rate: 0/1 (0%)" in result.output
    # No lexicon in this folder: the mock rewriter leaves the question as typed.
    assert "r001" in result.output and "no rewrite" in result.output
    no_key = CliRunner().invoke(app, ["eval-rewrite", "--gold", str(gold), "--rewriter", "gemini"])
    assert no_key.exit_code == 2
