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


# --- per-law profile: heading rules, related texts ------------------------------------------

from morocco_legal_rag.ingest.profile import HeadingRules, ParseProfile, RelatedText  # noqa: E402

WIDTH = 600.0
BODY = 14.0
CENTERED = (265.0, 335.0)
MARGIN = (71.0, 157.0)


def laid_out(number: int, rows: list[tuple[str, float, tuple[float, float]]], **kw) -> PageText:  # type: ignore[no-untyped-def]
    base = page(number, [r[0] for r in rows], **kw)
    return PageText(
        page=base.page,
        lines=base.lines,
        markers=base.markers,
        footnotes=base.footnotes,
        line_sizes=[r[1] for r in rows],
        line_extents=[r[2] for r in rows],
        width=WIDTH,
        body_size=BODY,
    )


DECREE = RelatedText(
    law_id="decret-2-09-165",
    note_patterns={"fr": r"article (?P<num>premier|\d+) du décret n° 2-09-165"},
    from_rejected_headings=True,
    trim_notes=True,
)
PROFILE = ParseProfile(
    fr_headings_ignore_case=True,
    heading_rules=HeadingRules(enabled=True, allow_colon=True, drop_rejected=True),
    related=[DECREE],
)
NOTE = "Voir article premier du décret n° 2-09-165, précité. « La Commission nationale »"


def excerpt_pages() -> list[PageText]:
    return [
        laid_out(
            1,
            [
                ("CHAPITRE PREMIER : DISPOSITIONS GÉNÉRALES", 16.0, (89.0, 510.0)),
                ("Article 26", 15.0, CENTERED),
                ("Le responsable du traitement est tenu au secret.", BODY, (71.0, 528.0)),
                ("Article 27", 15.0, CENTERED),
                ("Il est institué une Commission nationale.", BODY, (71.0, 528.0)),
                ("Article premier:", 12.0, MARGIN),  # decree excerpt: three signals
                ("A cet effet, elle est chargée de donner son avis.", BODY, (71.0, 528.0)),
                ("Article 28", 12.0, CENTERED),  # small but centered and rising: kept
                ("Les décisions de la Commission sont motivées.", BODY, (71.0, 528.0)),
            ],
            markers={4: ("18",)},
            footnotes=[Footnote("18", NOTE)],
        )
    ]


def test_one_signal_never_rejects_a_heading_and_two_do() -> None:
    rejected: list[dict[str, object]] = []
    parsed = parse_articles(excerpt_pages(), "loi-09-08", Language.FR, PROFILE, rejected)
    assert [a.article_number for a in parsed] == ["26", "27", "28"]
    assert [r["number"] for r in rejected] == ["1"]
    assert rejected[0]["signals"] == ["small", "margin", "not_rising"]
    assert rejected[0]["after_article"] == "27"


def test_a_rejected_excerpt_is_dropped_and_linked() -> None:
    article_27 = parse_articles(excerpt_pages(), "loi-09-08", Language.FR, PROFILE)[1]
    assert "Article premier" not in article_27.text
    assert article_27.text.endswith("donner son avis.")
    assert article_27.related_ids == ["decret-2-09-165:1"]
    assert article_27.notes == ["Voir article premier du décret n° 2-09-165, précité."]


def test_rules_off_keep_the_code_du_travail_behavior() -> None:
    default = ParseProfile(fr_headings_ignore_case=True)
    parsed = parse_articles(excerpt_pages(), "loi-09-08", Language.FR, default)
    # Without the rules, "Article premier:" (with a colon) is text of article 27.
    assert [a.article_number for a in parsed] == ["26", "27", "28"]
    assert "Article premier:" in parsed[1].text
    assert parsed[1].related_ids == []


def test_empty_related_ids_are_not_serialized() -> None:
    plain = parse_articles(AR_PAGES, "code-du-travail", Language.AR)[0]
    assert "related_ids" not in plain.model_dump_json()
    linked = parse_articles(excerpt_pages(), "loi-09-08", Language.FR, PROFILE)[1]
    assert '"related_ids":["decret-2-09-165:1"]' in linked.model_dump_json()


def test_note_references_with_lists_and_unlinked_texts() -> None:
    from morocco_legal_rag.ingest.articles import related_notes

    profile = ParseProfile(
        related=[
            RelatedText(
                law_id="decret-2-09-165",
                note_patterns={"ar": r"المادتين\s+(?P<nums>\d+\s*و\s*\d+)\s+من\s+المرسوم"},
                trim_notes=True,
            ),
            RelatedText(
                law_id="decision-3-33-11",
                note_patterns={"ar": r"المادة\s+(?P<num>\d+)\s+من\s+مقرر"},
                trim_notes=True,
                link=False,
            ),
        ]
    )
    notes = [
        'أنظر المادتين 2 و3 من المرسوم، سالف الذكر. "نص المرسوم"',
        'انظر المادة 9 من مقرر. "نص"',
    ]
    related, kept = related_notes(notes, profile, Language.AR)
    assert related == ["decret-2-09-165:2", "decret-2-09-165:3"]  # the decision is not linked
    assert kept == ["أنظر المادتين 2 و3 من المرسوم، سالف الذكر.", "انظر المادة 9 من مقرر."]


def test_parse_report_lists_each_rejected_candidate() -> None:
    from morocco_legal_rag.ingest.pipeline import render_parse_report

    report = {
        "law_id": "loi-09-08",
        "articles": 67,
        "articles_by_language": {"ar": 67, "fr": 67},
        "with_related_ids": 16,
        "profile": PROFILE.model_dump(),
        "rejected_headings": [
            {
                "language": "fr",
                "page": 26,
                "line": "Article premier:",
                "number": "1",
                "after_article": "27",
                "signals": ["small", "margin", "not_rising"],
                "size": 12.0,
                "extent": [71.0, 157.0],
                "dropped": True,
            }
        ],
    }
    text = render_parse_report(report)
    assert "1 heading candidates rejected: small + margin + not_rising 1." in text
    assert "rejected lines are dropped" in text
    assert "| fr | 26 | Article premier: | 27 | small, margin, not_rising | 12.0 | 71-157 |" in text


def test_an_extra_heading_starts_the_code() -> None:
    from morocco_legal_rag.ingest.profile import ExtraHeading

    pages = [
        page(
            1,
            [
                "قانون رقم 70.03 بمثابة مدونة الأسرة",
                "باب تمهيدي: أحكام عامة",  # no definite article: not a level heading
                "المادة 1",
                "يسمى هذا القانون مدونة الأسرة.",
                "الكتاب الأول: الزواج",
                "المادة 4",
                "الزواج ميثاق تراض.",
            ],
        )
    ]
    default = parse_articles(pages, "code-de-la-famille", Language.AR)
    assert [a.article_number for a in default] == ["4"]  # 1 is taken for the preamble
    profile = ParseProfile(extra_headings_ar=[ExtraHeading(text="باب تمهيدي", level="الباب")])
    parsed = parse_articles(pages, "code-de-la-famille", Language.AR, profile)
    assert [a.article_number for a in parsed] == ["1", "4"]
    assert parsed[0].hierarchy_path == ["باب تمهيدي: أحكام عامة"]
    assert parsed[1].hierarchy_path == ["الكتاب الأول: الزواج"]  # a book clears the chapter
