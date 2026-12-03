from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from morocco_legal_rag.ingest.align import align_articles
from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import AmendingText, Article, Language, ParsedArticle

pytestmark = pytest.mark.unit

FR_DATE = date(2011, 10, 26)
AMENDMENTS = [
    AmendingText(
        law_number="02.21", dahir="1.21.01", bo_number="6959 bis", bo_date=date(2021, 2, 9)
    ),
    AmendingText(
        law_number="11.58", dahir="1.11.170", bo_number="5989 bis", bo_date=date(2011, 10, 26)
    ),
]


def art(
    number: str,
    language: Language,
    text: str = "نص",
    notes: list[str] | None = None,
    hierarchy: list[str] | None = None,
) -> ParsedArticle:
    return ParsedArticle(
        law_id="code-du-travail",
        language=language,
        article_number=number,
        hierarchy_path=hierarchy or [],
        text=text,
        search_text=search_text(text, language),
        notes=notes or [],
        paragraph_pages=[1] * len(text.splitlines()),
        page_start=1,
        page_end=1,
    )


def align(ar: list[ParsedArticle], fr: list[ParsedArticle], ar_footnotes: list[str] = ()):
    articles = align_articles(
        ar, fr, ar_footnotes=ar_footnotes, fr_version_date=FR_DATE, amendments=AMENDMENTS
    )
    return {a.article_number: a for a in articles}


def test_unchanged_article_is_not_flagged() -> None:
    result = align([art("1", Language.AR)], [art("1", Language.FR, "Texte")])
    assert result["1"].fr_version_mismatch is False
    assert result["1"].fr_mismatch_reasons == []


def test_separate_hierarchy_lists_per_language() -> None:
    result = align(
        [art("1", Language.AR, hierarchy=["الكتاب التمهيدي", "القسم الأول: مجال التطبيق"])],
        [art("1", Language.FR, "Texte", hierarchy=["Livre préliminaire", "Titre PREMIER"])],
    )
    assert result["1"].hierarchy_path_ar == ["الكتاب التمهيدي", "القسم الأول: مجال التطبيق"]
    assert result["1"].hierarchy_path_fr == ["Livre préliminaire", "Titre PREMIER"]


def test_status_difference_is_flagged() -> None:  # article 256 of the Code du travail
    result = align(
        [art("256", Language.AR, "يستحق الأجير")],
        [art("256", Language.FR, "", notes=["Abrogé par l'article unique de la loi 48-06."])],
    )
    assert result["256"].fr_version_mismatch is True
    assert any("status differs" in r for r in result["256"].fr_mismatch_reasons)


def test_note_about_a_cited_text_being_repealed_is_not_a_status_difference() -> None:
    result = align(
        [art("390", Language.AR)],
        [art("390", Language.FR, "Texte", notes=["Les dahirs cités sont abrogés par la loi."])],
    )
    assert result["390"].fr_version_mismatch is False


def test_amendment_named_in_a_note_after_the_french_date_is_flagged() -> None:
    note = "تم تغيير وتتميم المادة 32 أعلاه، بمقتضى المادة الأولى من القانون رقم 02.21"
    result = align(
        [art("32", Language.AR), art("33", Language.AR)],
        [art("32", Language.FR, "x"), art("33", Language.FR, "x")],
        ar_footnotes=[note],
    )
    assert result["32"].fr_version_mismatch is True
    assert "02.21 (2021)" in result["32"].fr_mismatch_reasons[0]
    assert result["33"].fr_version_mismatch is False


def test_amendment_up_to_the_french_date_is_not_flagged() -> None:
    note = "حلت عبارة محكمة النقض محل العبارة السابقة بمقتضى القانون 11.58"
    result = align([art("575", Language.AR, notes=[note])], [art("575", Language.FR, "x")])
    assert result["575"].fr_version_mismatch is False


def test_law_wide_multiword_substitution_flags_articles_using_the_term() -> None:
    note = (
        'تم إحلال تسمية "العاملات أو العمال المنزليين" محل تسمية "خدم البيوت" '
        "بمقتضى المادة 26 من القانون رقم 19.12 (10 أغسطس 2016)"
    )
    result = align(
        [
            art("4", Language.AR, "شروط الشغل المتعلقة بالعاملات أو العمال المنزليين"),
            art("5", Language.AR, "نص آخر"),
        ],
        [art("4", Language.FR, "x"), art("5", Language.FR, "x")],
        ar_footnotes=[note],
    )
    assert result["4"].fr_version_mismatch is True
    assert result["5"].fr_version_mismatch is False
    assert "26" not in result  # "المادة 26 من القانون" is the amending law's article


def test_article_in_one_language_only() -> None:
    result = align([art("7", Language.AR)], [])
    assert result["7"].text_fr is None
    assert result["7"].fr_mismatch_reasons == ["no French version of this article"]


def test_flag_and_reasons_must_agree() -> None:
    with pytest.raises(ValidationError, match="fr_version_mismatch"):
        Article(
            law_id="code-du-travail",
            article_number="1",
            text_ar="نص",
            text_fr="x",
            search_text_ar="نص",
            search_text_fr="x",
            hierarchy_path_ar=[],
            hierarchy_path_fr=[],
            pages_ar=(1, 1),
            pages_fr=(1, 1),
            fr_version_mismatch=True,
            fr_mismatch_reasons=[],
        )


def test_an_article_of_another_law_is_not_read_as_a_shorter_number() -> None:
    from morocco_legal_rag.ingest.align import _notes_naming_articles

    note = "تم تغيير المادة 11 من القانون رقم 2-00 المتعلق بحقوق المؤلف"
    assert _notes_naming_articles([note]) == {}  # not article "1" by backtracking
    assert set(_notes_naming_articles(["تم تغيير المادة 11 أعلاه"])) == {"11"}


def test_only_notes_about_this_law_flag_when_scoped() -> None:
    from morocco_legal_rag.ingest.align import this_law_filter

    keep = this_law_filter([r"09\.08", r"1\.09\.15"])
    assert keep('حلت عبارة "رئيس الحكومة" محل عبارة "الوزير الأول" طبقا لأحكام دستور 2011.')
    assert keep("تم تغيير هذه المادة بمقتضى القانون رقم 09.08")
    assert not keep("تم تغيير المادة 11 من القانون رقم 2-00 المتعلق بحقوق المؤلف")
    assert not keep("ظهير شريف رقم 1.59.413 بالمصادقة على مجموعة القانون الجنائي، كما تم تغييره")
