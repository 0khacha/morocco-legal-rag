from __future__ import annotations

from pathlib import Path

import pytest

from morocco_legal_rag.evaluation.golden import load_golden
from morocco_legal_rag.lang.darija import Lexicon, LexiconEntry, analyze

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]


def lexicon(status: str = "reviewed") -> Lexicon:
    return Lexicon(
        entries=[
            LexiconEntry(darija="السوايع", msa="الساعات", fr="heures", status=status),  # type: ignore[arg-type]
            LexiconEntry(darija="الخدمة", msa="الشغل", fr="travail", status=status),  # type: ignore[arg-type]
            LexiconEntry(darija="طردني", msa="فصلني", fr="licencié", status=status),  # type: ignore[arg-type]
            LexiconEntry(darija="بلا سبب", msa="دون مبرر مقبول", fr="sans motif", status=status),  # type: ignore[arg-type]
        ]
    )


def test_marker_makes_a_query_darija() -> None:
    result = analyze("شنو هي الحقوق ديالي؟", None)
    assert result.is_darija
    assert result.markers == ["شنو", "ديالي"]


@pytest.mark.parametrize(
    "query",
    [
        "طردني صاحب العمل بدون سبب واضح",  # one lexicon term that is also MSA
        "عقدي غير محدد المدة",  # غير is MSA
        "ما هي مدة الشغل العادية؟",
        "Quelle est la durée du travail ?",
    ],
)
def test_msa_and_french_queries_are_not_darija(query: str) -> None:
    assert not analyze(query, lexicon()).is_darija


def test_two_lexicon_terms_without_marker_are_darija() -> None:
    result = analyze("طردني من الخدمة", lexicon())
    assert result.is_darija
    assert result.terms == ["طردني", "الخدمة"]


def test_rewrite_uses_reviewed_entries_prefixes_and_longest_match() -> None:
    result = analyze("شحال السوايع فالخدمة بلا سبب؟", lexicon())
    assert result.rewritten == "شحال الساعات الشغل دون مبرر مقبول؟"


def test_unreviewed_entries_detect_but_never_rewrite() -> None:
    result = analyze("شحال السوايع ديال الخدمة؟", lexicon("unreviewed"))
    assert result.is_darija
    assert result.terms == ["السوايع", "الخدمة"]
    assert result.rewritten is None


@pytest.mark.parametrize("status", ["ai-reviewed", "needs-human"])
def test_ai_reviewed_and_flagged_entries_detect_but_never_rewrite(status: str) -> None:
    result = analyze("شحال السوايع ديال الخدمة؟", lexicon(status))
    assert result.terms == ["السوايع", "الخدمة"]
    assert result.rewritten is None


def test_rejected_entries_are_ignored() -> None:
    assert analyze("طردني من الخدمة", lexicon("rejected")).terms == []


def test_msa_query_is_not_rewritten_even_with_reviewed_terms() -> None:
    assert analyze("طردني صاحب العمل", lexicon()).rewritten is None


def test_committed_lexicon_is_valid_and_unique() -> None:
    lx = Lexicon.load(REPO / "data" / "lexicons" / "darija_msa.yaml")
    terms = [e.darija for e in lx.entries]
    assert len(terms) == len(set(terms))
    assert len(terms) >= 40


def test_golden_questions_are_detected_exactly() -> None:
    golden = load_golden(REPO / "data" / "eval" / "golden.yaml")
    lx = Lexicon.load(REPO / "data" / "lexicons" / "darija_msa.yaml")
    wrong = [
        e.id
        for e in golden.entries
        if (e.language in ("darija", "arabizi")) != analyze(e.question, lx).is_darija
    ]
    assert wrong == []


@pytest.mark.parametrize(
    ("question", "darija"),
    [
        ("ما هي شروط عقد الزواج؟", False),  # MSA family questions stay MSA
        ("هل يحق للمطلقة النفقة؟", False),
        ("مراتي بغات تطلق، شكون ياخد الولاد؟", True),
        ("الورث ديال بابا، شحال كيطيح لي؟", True),
    ],
)
def test_family_terms_detect_darija_without_flagging_msa(question: str, darija: bool) -> None:
    committed = Lexicon.load(REPO / "data" / "lexicons" / "darija_msa.yaml")
    assert analyze(question, committed).is_darija is darija
