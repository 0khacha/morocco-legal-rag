from __future__ import annotations

import pytest

from morocco_legal_rag.ingest.articles import parse_articles
from morocco_legal_rag.ingest.pdf import Footnote, PageText
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit


def page(
    number: int,
    lines: list[str],
    markers: dict[int, tuple[str, ...]] | None = None,
    footnotes: list[Footnote] | None = None,
) -> PageText:
    markers = markers or {}
    return PageText(
        page=number,
        lines=lines,
        markers=[markers.get(i, ()) for i in range(len(lines))],
        footnotes=footnotes or [],
    )


AR_PAGES = [
    page(1, ["ظهير شريف", "المادة 1", "نص الظهير قبل المدونة."]),  # preamble: skipped
    page(
        2,
        [
            "الكتاب الأول: الاتفاقيات المتعلقة",
            "بالشغل",  # the title wraps onto a second line
            "القسم الأول: عقد الشغل",
            "المادة 1",
            "تسري أحكام هذا القانون على الأشخاص المرتبطين بعقد شغل،",
            "أيا كانت طرق تنفيذه.",
            "المادة 2",
            "تسري أحكام هذا القانون أيضا على:",
            "1 – الأشخاص الذين يضعون أنفسهم",
            "رهن إشارة الزبناء؛",
            "2 – الأجراء المشتغلين بمنازلهم.",
            "تراجع المادة 1 أعلاه.",
        ],
        markers={5: ("7",)},
        footnotes=[Footnote("7", "تم تغيير هذه المادة.")],
    ),
    page(3, ["الباب الثاني: إنشاء عقد الشغل", "المادة 3", "يبرم عقد الشغل لمدة غير محددة."]),
]


@pytest.fixture
def ar_articles():
    return parse_articles(AR_PAGES, "code-du-travail", Language.AR)


def test_preamble_articles_are_skipped(ar_articles) -> None:
    assert [a.article_number for a in ar_articles] == ["1", "2", "3"]


def test_cross_reference_is_not_a_heading(ar_articles) -> None:
    assert ar_articles[1].text.endswith("تراجع المادة 1 أعلاه.")


def test_hierarchy_is_a_list_of_headings(ar_articles) -> None:
    assert ar_articles[0].hierarchy_path == [
        "الكتاب الأول: الاتفاقيات المتعلقة بالشغل",
        "القسم الأول: عقد الشغل",
    ]
    assert ar_articles[2].hierarchy_path == [
        "الكتاب الأول: الاتفاقيات المتعلقة بالشغل",
        "القسم الأول: عقد الشغل",
        "الباب الثاني: إنشاء عقد الشغل",
    ]


def test_lines_reflow_into_paragraphs_top_to_bottom(ar_articles) -> None:
    assert ar_articles[0].text == (
        "تسري أحكام هذا القانون على الأشخاص المرتبطين بعقد شغل، أيا كانت طرق تنفيذه."
    )
    assert ar_articles[1].text.splitlines() == [
        "تسري أحكام هذا القانون أيضا على:",
        "1 – الأشخاص الذين يضعون أنفسهم رهن إشارة الزبناء؛",
        "2 – الأجراء المشتغلين بمنازلهم.",
        "تراجع المادة 1 أعلاه.",
    ]


def test_markers_resolve_to_footnotes_on_the_same_page(ar_articles) -> None:
    assert ar_articles[0].notes == ["تم تغيير هذه المادة."]
    assert ar_articles[1].notes == []


def test_pages_and_search_text(ar_articles) -> None:
    assert (ar_articles[2].page_start, ar_articles[2].page_end) == (3, 3)
    assert ar_articles[0].search_text.startswith("تسري احكام")
    assert ar_articles[0].text.startswith("تسري أحكام")


def test_unnumbered_note_used_for_the_only_orphan_marker() -> None:
    pages = [
        page(
            1,
            ["Livre premier", "Article 193", "Texte"],
            markers={2: ("14",)},
            footnotes=[Footnote(None, "Complété par la loi 032.26.")],
        ),
    ]
    [article] = parse_articles(pages, "code-du-travail", Language.FR)
    assert article.notes == ["Complété par la loi 032.26."]


def test_french_headings_and_article_premier() -> None:
    pages = [
        page(
            11,
            [
                "Livre préliminaire",
                "Titre PREMIER: Champ d'application",
                "Article premier",
                "Les dispositions de la présente loi s'appliquent aux dommages-",
                "intérêts.",
                "Article 2",
                "Voir l'article 37 ci-dessus.",
            ],
        ),
    ]
    articles = parse_articles(pages, "code-du-travail", Language.FR)
    assert [a.article_number for a in articles] == ["1", "2"]
    assert articles[0].hierarchy_path == [
        "Livre préliminaire",
        "Titre PREMIER: Champ d'application",
    ]
    assert articles[0].text.endswith("aux dommages-intérêts.")
    assert articles[1].text == "Voir l'article 37 ci-dessus."


def test_repealed_article_has_empty_text() -> None:
    pages = [page(94, ["Livre II", "Article 256", "Article 257", "Texte."])]
    articles = parse_articles(pages, "code-du-travail", Language.FR)
    assert [(a.article_number, a.text) for a in articles] == [("256", ""), ("257", "Texte.")]
