from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from morocco_legal_rag.evaluation.golden import (
    GoldenEntry,
    GoldenSet,
    check_golden,
    leakage,
    load_golden,
    render_entries,
    shared_runs,
)
from morocco_legal_rag.schemas import Article, Language

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]
TEXT_FR = (
    "La salariée en état de grossesse attesté par certificat médical dispose d'un congé de "
    "maternité de quatorze semaines."
)
TEXT_AR = "تتمتع الأجيرة، التي ثبت حملها بشهادة طبية، بإجازة ولادة مدتها أربعة عشر أسبوعا."


def entry(**overrides: Any) -> GoldenEntry:
    data: dict[str, Any] = {
        "id": "g001",
        "question": "Ma femme va accoucher, combien de semaines de congé a-t-elle ?",
        "language": "fr",
        "expected_articles": ["code-du-travail:152"],
        "key_facts": ["quatorze semaines"],
        "type": "single",
    }
    return GoldenEntry(**{**data, **overrides})


def article(number: str = "152") -> Article:
    return Article.model_construct(article_number=number, text_ar=TEXT_AR, text_fr=TEXT_FR)


def test_entry_defaults_to_draft() -> None:
    assert entry().status == "draft"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"type": "no_answer"}, "no expected articles"),
        ({"expected_articles": []}, "required"),
        ({"key_facts": []}, "required"),
        ({"type": "multi_article"}, "at least 2 articles"),
        ({"type": "named_article"}, "must name its expected articles"),
        ({"type": "named_article", "question": "Que dit l'article 39 ?"}, "must name"),
        ({"id": "q1"}, "pattern"),
        ({"language": "en"}, "language"),
        ({"status": "done"}, "status"),
        ({"status": "rejected"}, "needs a review_note"),
    ],
)
def test_invalid_entries(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        entry(**overrides)


def test_valid_special_types() -> None:
    entry(type="named_article", question="Que dit l'article 152 sur la maternité ?")
    entry(type="multi_article", expected_articles=["code-du-travail:152", "code-du-travail:153"])
    entry(type="no_answer", expected_articles=[], key_facts=[])


def test_ids_must_be_unique() -> None:
    with pytest.raises(ValidationError, match="unique"):
        GoldenSet(entries=[entry(), entry()])


def test_reviewed_and_batches() -> None:
    entries = [entry(id=f"g{i:03d}", status="reviewed" if i % 2 else "draft") for i in range(45)]
    golden = GoldenSet(entries=entries)
    assert len(golden.reviewed) == 22
    assert [len(golden.batch(n)) for n in (1, 2, 3, 4)] == [20, 20, 5, 0]
    assert golden.batch(2)[0].id == "g020"


def test_shared_runs_fold_case_accents_and_arabic_letters() -> None:
    runs = shared_runs("Elle DISPOSE d'un congé de MATERNITÉ ?", TEXT_FR, Language.FR)
    assert runs == ["dispose d un congé de", "d un congé de maternité"]
    assert shared_runs("مدتها اربعه عشر اسبوعا فقط", TEXT_AR, Language.AR) == []  # 4 words
    assert shared_runs("بإجازة ولادة مدتها أربعة عشر", TEXT_AR, Language.AR) == [
        "باجازه ولاده مدتها اربعه عشر"
    ]


def test_leakage_checks_both_languages_of_each_expected_article() -> None:
    articles = {"code-du-travail:152": article()}
    assert leakage(entry(), articles) == []
    copied = entry(question="Quelle durée pour un congé de maternité de quatorze semaines ?")
    assert leakage(copied, articles) == [
        "art. code-du-travail:152: un congé de maternité de",
        "art. code-du-travail:152: congé de maternité de quatorze",
        "art. code-du-travail:152: de maternité de quatorze semaines",
    ]
    copied_ar = entry(question="هل ثبت حملها بشهادة طبية كافية؟", language="ar")
    assert leakage(copied_ar, articles) == []  # only 4 words in a row
    assert leakage(entry(question="بإجازة ولادة مدتها أربعة عشر أسبوعا؟"), articles)


def test_check_reports_leaks_and_unknown_articles() -> None:
    golden = GoldenSet(
        entries=[
            entry(),
            entry(id="g002", question="Un congé de maternité de quatorze semaines ?"),
            entry(id="g003", expected_articles=["code-du-travail:999"]),
        ]
    )
    problems = check_golden(golden, {"code-du-travail:152": article()})
    assert list(problems) == ["g002", "g003"]
    assert problems["g003"] == ["article code-du-travail:999 is not in the corpus"]


def test_render_shows_each_question_with_its_articles() -> None:
    sheet = render_entries(
        [entry(), entry(id="g002", expected_articles=["code-du-travail:999"])],
        {"code-du-travail:152": article()},
        "Batch 1",
    )
    assert sheet.startswith("# Batch 1")
    assert "2 entries; by language: fr 2; by type: single 2." in sheet
    assert "## g001 · fr · single · draft" in sheet
    assert "**art. code-du-travail:152:** La salariée" in sheet
    assert "art. code-du-travail:999: not in the corpus" in sheet
    assert "**Leakage check (5-word runs):** none" in sheet


def test_committed_golden_set_has_the_planned_mix() -> None:
    golden = load_golden(REPO / "data" / "eval" / "golden.yaml")
    entries = golden.entries
    assert len(entries) >= 100

    def count(kind: str) -> int:
        return sum(
            (e.type if e.type in ("named_article", "no_answer") else e.language) == kind
            for e in entries
        )

    assert count("fr") >= 30
    assert count("ar") >= 30
    assert count("darija") >= 8
    assert count("named_article") >= 8
    assert count("no_answer") >= 8
    assert sum(e.type == "multi_article" for e in entries) >= 10
    darija = [e for e in entries if e.language == "darija"]
    assert all("needs-review" in (e.notes or "") for e in darija)


def test_committed_golden_batch_one_is_balanced() -> None:
    golden = load_golden(REPO / "data" / "eval" / "golden.yaml")
    batch = golden.batch(1)
    types = [e.type for e in batch]
    assert types.count("multi_article") >= 2
    # g020 became answerable once the Code de la famille was indexed: one left, g019.
    assert types.count("no_answer") >= 1
    assert types.count("named_article") >= 2
    assert sum(e.language == "darija" for e in batch) >= 2


def test_review_statuses() -> None:
    entries = [
        entry(id="g001", status="reviewed"),
        entry(id="g002", status="ai-reviewed", review_note="fixed a key fact"),
        entry(id="g003", status="needs-human"),
        entry(id="g004", status="rejected", review_note="duplicate of g001"),
        entry(id="g005"),
    ]
    golden = GoldenSet(entries=entries)
    assert [e.id for e in golden.reviewed] == ["g001"]
    assert [e.id for e in golden.runnable] == ["g001", "g002", "g003", "g005"]
    assert [e.id for e in golden.at_least("reviewed")] == ["g001"]
    assert [e.id for e in golden.at_least("ai-reviewed")] == ["g001", "g002"]
    assert golden.at_least("draft") == golden.runnable


def test_at_least_filters_languages() -> None:
    golden = GoldenSet(
        entries=[
            entry(id="g001", status="reviewed"),
            entry(id="g002", language="arabizi", question="wach lpatron y9der yjrini?"),
        ]
    )
    assert [e.id for e in golden.at_least("draft", ["arabizi"])] == ["g002"]
    assert [e.id for e in golden.at_least("draft", ["fr", "arabizi"])] == ["g001", "g002"]
    assert golden.at_least("reviewed", ["arabizi"]) == []
