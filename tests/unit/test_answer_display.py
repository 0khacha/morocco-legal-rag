from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from morocco_legal_rag.generate.answer import (
    blockquote,
    de_phrase,
    searched_rewrites,
    understood_as,
    with_counterparts,
)
from morocco_legal_rag.lang.darija import DarijaAnalysis
from morocco_legal_rag.retrieve.search import SearchResult
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("le droit pénal (Code pénal)", "du droit pénal (Code pénal)"),
        ("les contrats civils et le bail", "des contrats civils et le bail"),
        ("la fiscalité", "de la fiscalité"),
        ("l'état civil", "de l'état civil"),
        ("Le droit commercial", "Du droit commercial"),
        ("lettres de change", "de lettres de change"),
    ],
)
def test_de_is_contracted_before_le_and_les(phrase: str, expected: str) -> None:
    assert de_phrase(phrase) == expected


def test_a_quote_through_a_list_stays_one_blockquote() -> None:
    quote = (
        "تعد ستة وعشرون يوما من الشغل الفعلي بمثابة شهر من الشغل؛\n"
        "- تعد كل فترة شغل مدتها 191 ساعة بمثابة شهر من الشغل.\n"
        "1. premier point\n"
        "2) second point"
    )
    assert blockquote(quote) == [
        "   > تعد ستة وعشرون يوما من الشغل الفعلي بمثابة شهر من الشغل؛",
        "   > \\- تعد كل فترة شغل مدتها 191 ساعة بمثابة شهر من الشغل.",
        "   > 1\\. premier point",
        "   > 2\\) second point",
    ]
    assert blockquote("-5 % du salaire") == ["   > -5 % du salaire"]  # not a list marker


def _result(*, llm: bool) -> SearchResult:
    lexicon = "كم عدد الساعات ديال الشغل الأسبوع؟"
    result = SearchResult(
        query="شحال ديال السوايع فالسيمانة؟",
        script="ar",
        article_refs=[],
        bm25_languages=["ar"],
        hits=[],
        top_score=0.9,
        darija=DarijaAnalysis(is_darija=True, rewritten=lexicon),
    )
    if llm:
        result.rewritten = "ما هو عدد ساعات العمل في الأسبوع؟"
        result.rewrite_kinds = ["llm"]
        result.rewrite_queries = [result.rewritten, "Combien d'heures de travail par semaine ?"]
        result.rewrite_fr = "Combien d'heures de travail par semaine ?"
    else:
        result.rewritten = lexicon
        result.rewrite_kinds = ["darija"]
        result.rewrite_queries = [lexicon]
    return result


def test_the_verbose_lines_show_the_rewrite_that_was_searched() -> None:
    result = _result(llm=True)
    lines = searched_rewrites(result)
    assert lines == [
        "- rewritten query (searched): ما هو عدد ساعات العمل في الأسبوع؟ (llm)",
        "- also searched: Combien d'heures de travail par semaine ?",
        "- lexicon rewrite (not searched): كم عدد الساعات ديال الشغل الأسبوع؟",
    ]
    shown = understood_as(result, Language.AR)
    assert shown is not None and result.rewritten in shown  # the same query as searched


def test_a_searched_lexicon_rewrite_is_listed_once() -> None:
    result = _result(llm=False)
    assert searched_rewrites(result) == [
        "- rewritten query (searched): كم عدد الساعات ديال الشغل الأسبوع؟ (darija)"
    ]
    shown = understood_as(result, Language.AR)
    assert shown is not None and result.rewritten in shown


def _chunk(chunk_id: str, counterpart: str | None = None, *, stale: bool = False) -> Any:
    language = Language.AR if ":ar:" in chunk_id else Language.FR
    return SimpleNamespace(
        chunk_id=chunk_id,
        metadata=SimpleNamespace(language=language, fr_version_mismatch=stale),
        aligned_counterpart_id=counterpart,
        counterpart_ids=[counterpart] if counterpart else [],
    )


def test_an_article_found_only_in_the_other_language_gets_its_answer_language_text() -> None:
    fr42 = _chunk("cf:fr:art-42:p01", "cf:ar:art-42:p01")
    ar42 = _chunk("cf:ar:art-42:p01", "cf:fr:art-42:p01")
    ar46 = _chunk("cf:ar:art-46:p01", "cf:fr:art-46:p01")
    fr46 = _chunk("cf:fr:art-46:p01", "cf:ar:art-46:p01")
    fr98 = _chunk("cf:fr:art-98:p01", "cf:ar:art-98:p01")
    ar98 = _chunk("cf:ar:art-98:p01", "cf:fr:art-98:p01")
    fr36 = _chunk("cf:fr:art-36:p01", "cf:ar:art-36:p01")
    ar36 = _chunk("cf:ar:art-36:p01")
    store = {c.chunk_id: c for c in (fr42, ar42, ar46, fr46, fr98, ar98, fr36, ar36)}

    got = with_counterparts([fr46, fr42, ar46, fr98, fr36], Language.AR, store)

    # art. 46 is already there in Arabic; 42 and 98 get theirs, after the retrieved excerpts
    # (whose order is kept); 36 is past the cap of 2.
    assert [c.chunk_id for c in got] == [
        "cf:fr:art-46:p01",
        "cf:fr:art-42:p01",
        "cf:ar:art-46:p01",
        "cf:fr:art-98:p01",
        "cf:fr:art-36:p01",
        "cf:ar:art-42:p01",
        "cf:ar:art-98:p01",
    ]
    assert with_counterparts([ar46, fr46], Language.AR, store) == [ar46, fr46]
    stale_fr = _chunk("cdt:fr:art-4:p01", "cdt:ar:art-4:p01", stale=True)
    ar4 = _chunk("cdt:ar:art-4:p01", "cdt:fr:art-4:p01")
    stale_store = {"cdt:fr:art-4:p01": stale_fr, "cdt:ar:art-4:p01": ar4}
    assert with_counterparts([ar4], Language.FR, stale_store) == [ar4]  # no outdated French
