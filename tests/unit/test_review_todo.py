from __future__ import annotations

from pathlib import Path

import pytest

from morocco_legal_rag.evaluation.golden import GoldenEntry, GoldenSet, load_golden
from morocco_legal_rag.evaluation.review import render_review_todo, verify_items
from morocco_legal_rag.lang.darija import Lexicon, LexiconEntry

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]
VERIFY = """# Facts

## Law

### Publication

| Field | Status | What |
|---|---|---|
| date | TODO:verify | check it |
| number | confirmed | ok |

### Other

| Field | Status |
|---|---|
| x | done |
"""


def test_verify_items_keep_only_todo_rows_with_their_header() -> None:
    items = verify_items(VERIFY)
    assert "#### Law / Publication" in items
    assert "| date | TODO:verify | check it |" in items
    assert "| number | confirmed | ok |" not in items
    assert not any("Other" in line for line in items)


def test_checklist_lists_drafts_unreviewed_terms_and_facts() -> None:
    entries = [
        GoldenEntry(
            id="g001",
            question="Combien de jours de congé ?",
            language="fr",
            expected_articles=["code-du-travail:231"],
            key_facts=["un jour et demi par mois"],
            type="single",
        ),
        GoldenEntry(
            id="g002",
            question="Question déjà revue ?",
            language="fr",
            expected_articles=["code-du-travail:231"],
            key_facts=["x"],
            type="single",
            status="reviewed",
        ),
        GoldenEntry(
            id="g003",
            question="Combien d'heures par semaine ?",
            language="fr",
            expected_articles=["code-du-travail:184"],
            key_facts=["44 heures"],
            type="single",
            status="ai-reviewed",
            review_note="fait reformulé",
        ),
    ]
    lexicon = Lexicon(
        entries=[
            LexiconEntry(darija="الكونجي", msa="العطلة", fr="congé", status="unreviewed"),
            LexiconEntry(darija="السانديكا", msa="النقابة", fr="syndicat", status="needs-human"),
            LexiconEntry(darija="الخدمة", msa="الشغل", fr="travail", status="reviewed"),
        ]
    )
    text = render_review_todo(GoldenSet(entries=entries), lexicon, VERIFY)
    assert "| Golden questions | 2 of 3 |" in text
    assert "| Darija lexicon entries | 2 of 3 |" in text
    assert "| Facts to verify | 1 |" in text
    assert "| ☐ | g001 | fr | single | Combien de jours de congé ? | code-du-travail:231 |" in text
    assert "g002" not in text
    assert "| ☐ | الكونجي | العطلة | congé | - |" in text
    assert "| ai-reviewed: fait reformulé |" in text
    assert "| ☐ | السانديكا | النقابة | syndicat | needs-human |" in text
    assert "الخدمة" not in text


def test_committed_review_todo_is_up_to_date() -> None:
    expected = render_review_todo(
        load_golden(REPO / "data" / "eval" / "golden.yaml"),
        Lexicon.load(REPO / "data" / "lexicons" / "darija_msa.yaml"),
        (REPO / "docs" / "VERIFY.md").read_text(encoding="utf-8"),
    )
    actual = (REPO / "docs" / "REVIEW_TODO.md").read_text(encoding="utf-8")
    assert actual == expected, "docs/REVIEW_TODO.md is stale: run `mlrag review-todo`"
