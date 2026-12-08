"""The Streamlit UI with a fake API client (no server, no model)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, ClassVar

import httpx
import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest

import morocco_legal_rag.ui.client as client_module
from morocco_legal_rag.ui.client import ApiClient, ApiError
from morocco_legal_rag.ui.render import (
    RTL_PAGE_CSS,
    block,
    found_list,
    paragraph,
    source_title,
    with_law,
)
from morocco_legal_rag.ui.texts import EXAMPLES, LABELS

pytestmark = pytest.mark.unit

DATE = "⁦2021-07-29⁩"  # an ISO date kept left to right in a plain-text label

APP = Path(__file__).resolve().parents[2] / "src" / "morocco_legal_rag" / "ui" / "app.py"

SOURCE = {
    "number": 1,
    "chunk_id": "code-de-la-famille:ar:art-171:p01",
    "law_id": "code-de-la-famille",
    "law_title": "مدونة الأسرة",
    "article_number": "171",
    "language": "ar",
    "direction": "rtl",
    "version_label": "صيغة 2021-07-29",
    "quote": "تخول الحضانة للأم، ثم للأب، ثم لأم الأم",
    "stale_french": False,
    "authoritative_for": None,
    "see_also_for": None,
}
ANSWER = {
    "question": EXAMPLES[4],
    "answer_language": "ar",
    "direction": "rtl",
    "refused": False,
    "refusal_kind": None,
    "message": None,
    "paragraphs": [{"text": "تنص المادة 171 على ما يلي: «تخول الحضانة للأم»", "sources": [1]}],
    "sources": [SOURCE],
    "warnings": [],
    "personal_note": "لحالة شخصية، يمكن استشارة محام أو عدل.",
    "understood_as": "فهمت سؤالك هكذا: من له الحق في حضانة الأطفال بعد الطلاق؟",
    "disclaimer": "معلومات قانونية عامة وليست استشارة قانونية.",
    "ambiguous_articles": {},
    "timings_ms": {"rerank": 1000.0},
}
WHICH_LAW = {
    **ANSWER,
    "question": "Que dit l'article 5 ?",
    "answer_language": "fr",
    "direction": "ltr",
    "refused": True,
    "refusal_kind": "which_law",
    "message": "Plusieurs textes ont un article 5 : … Duquel parlez-vous ?",
    "paragraphs": [],
    "sources": [],
    "personal_note": None,
    "ambiguous_articles": {
        "5": [
            {"law_id": "code-du-travail", "title_fr": "Code du travail", "title_ar": "مدونة الشغل"},
            {"law_id": "loi-09-08", "title_fr": "Loi n° 09-08", "title_ar": "القانون رقم 09.08"},
        ]
    },
}
ARTICLE = {
    "law_id": "code-de-la-famille",
    "article_number": "171",
    "title_fr": "Code de la famille",
    "title_ar": "مدونة الأسرة",
    "versions": [
        {"language": "ar", "direction": "rtl", "text": "تخول الحضانة للأم", "hierarchy": [],
         "version_label_fr": "version du 2021-07-29", "version_label_ar": "صيغة 2021-07-29"},
        {"language": "fr", "direction": "ltr", "text": "La garde est confiée à la mère",
         "hierarchy": [], "version_label_fr": "version du 2016-02-04",
         "version_label_ar": "صيغة 2016-02-04"},
    ],
    "related_ids": [],
}  # fmt: skip


LAWS = [
    {"law_id": "code-du-travail", "title_fr": "Code du travail", "title_ar": "مدونة الشغل",
     "versions": {}},
    {"law_id": "code-de-la-famille", "title_fr": "Code de la famille", "title_ar": "مدونة الأسرة",
     "versions": {"ar": {"fr": "version du 2021-07-29", "ar": "صيغة 2021-07-29"}}},
]  # fmt: skip


class FakeClient:
    """Stands in for the API; records the questions asked."""

    asked: ClassVar[list[str]] = []
    answer: ClassVar[dict[str, Any]] = ANSWER
    error: ClassVar[ApiError | None] = None
    llm_rewriting: ClassVar[bool] = False
    llm_answers: ClassVar[bool] = False

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    def ask(self, question: str) -> dict[str, Any]:
        FakeClient.asked.append(question)
        if FakeClient.error is not None:
            raise FakeClient.error
        return FakeClient.answer

    def ask_steps(self, question: str, on_step: Any, on_found: Any = None) -> dict[str, Any]:
        on_step("searching")
        on_step("ranking")
        if on_found is not None:
            on_found([SOURCE])
        on_step("writing")
        return self.ask(question)

    def queue(self) -> dict[str, Any]:
        return {"busy": False, "waiting": 0}

    def laws(self) -> list[dict[str, Any]]:
        return LAWS

    def ready(self) -> dict[str, Any]:
        return {
            "status": "ready",
            "llm_rewriting": FakeClient.llm_rewriting,
            "llm_answers": FakeClient.llm_answers,
        }

    def article(self, law_id: str, number: str) -> dict[str, Any]:
        return ARTICLE


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    import streamlit as st

    monkeypatch.setattr(client_module, "ApiClient", FakeClient)
    FakeClient.asked, FakeClient.answer, FakeClient.error = [], ANSWER, None
    FakeClient.llm_rewriting = False
    FakeClient.llm_answers = False
    st.cache_resource.clear()
    st.cache_data.clear()
    test = AppTest.from_file(str(APP), default_timeout=30)
    test.run()
    assert not test.exception
    return test


def markdown(test: AppTest) -> str:
    return "\n".join(m.value for m in test.markdown)


def button(test: AppTest, label: str):  # type: ignore[no-untyped-def]
    return next(b for b in test.button if b.label == label)


# --- pure helpers ---------------------------------------------------------------------------


def test_blocks_are_escaped_and_directed() -> None:
    html = block("<script>alert(1)</script>\nligne", "ltr")
    assert "<script>" not in html and "&lt;script&gt;" in html and "<br>" in html
    assert 'dir="rtl"' in block("نص", "rtl") and "mlr-rtl" in block("نص", "rtl")
    assert paragraph("Texte", [1, 2], "ltr").endswith('<span class="mlr-cite">[1][2]</span></div>')
    assert '(صيغة <bdi dir="ltr">2021-07-29</bdi>)' in block("المادة 171 (صيغة 2021-07-29)", "rtl")


def test_arabic_labels_turn_the_whole_page_right_to_left(app: AppTest) -> None:
    assert RTL_PAGE_CSS not in markdown(app)
    app.sidebar.radio[0].set_value("العربية").run()
    assert RTL_PAGE_CSS in markdown(app)


def test_source_titles_in_each_ui_language() -> None:
    see_also = {**SOURCE, "see_also_for": "x"}
    assert source_title(SOURCE, "fr") == (
        f"1. مدونة الأسرة, article 171 (texte arabe, صيغة {DATE})"
    )
    assert source_title(see_also, "ar") == (
        f"1. مدونة الأسرة، المادة 171 (انظر أيضا، النص العربي، صيغة {DATE})"
    )
    by_id = {law["law_id"]: law for law in LAWS}
    assert source_title(SOURCE, "fr", by_id) == (
        f"1. Code de la famille, article 171 (texte arabe, version du {DATE})"
    )
    assert with_law("Que dit l'article 5 ?", "Code du travail") == (
        "Que dit l'article 5 ? (Code du travail)"
    )


def test_client_maps_api_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ask":
            return httpx.Response(429, json={"detail": "too many"}, headers={"Retry-After": "42"})
        return httpx.Response(503, json={"detail": "no index"})

    api = ApiClient("http://api", transport=httpx.MockTransport(handler))
    with pytest.raises(ApiError) as limited:
        api.ask("question")
    assert (limited.value.status, limited.value.retry_after) == (429, 42)
    with pytest.raises(ApiError) as starting:
        api.queue()
    assert starting.value.status == 503 and starting.value.detail == "no index"


# --- the page -------------------------------------------------------------------------------


def test_page_shows_the_banner_and_six_examples(app: AppTest) -> None:
    assert app.title[0].value == LABELS["fr"]["title"]
    assert LABELS["fr"]["banner"] in markdown(app)
    assert sorted(b.label for b in app.button if b.label in EXAMPLES) == sorted(EXAMPLES)
    assert "MockLLM" not in markdown(app)


def test_labels_switch_to_arabic(app: AppTest) -> None:
    app.sidebar.radio[0].set_value("العربية").run()
    assert app.title[0].value == LABELS["ar"]["title"]
    assert LABELS["ar"]["banner"] in markdown(app)


def test_an_example_is_asked_and_the_arabic_answer_is_right_to_left(app: AppTest) -> None:
    button(app, EXAMPLES[4]).click().run()
    assert FakeClient.asked == [EXAMPLES[4]]
    page = markdown(app)
    assert 'dir="rtl"' in page and "تخول الحضانة للأم" in page
    assert "mlr-note" in page and ANSWER["personal_note"] in page
    assert ANSWER["understood_as"] in page
    assert ANSWER["disclaimer"] in page
    # French labels: the law title and the version label come from /laws, in French
    assert app.expander[0].label == (
        f"1. Code de la famille, article 171 (texte arabe, version du {DATE})"
    )


def test_open_an_article_shows_arabic_and_french_side_by_side(app: AppTest) -> None:
    button(app, EXAMPLES[4]).click().run()
    button(app, LABELS["fr"]["open"]).click().run()
    page = markdown(app)
    assert "تخول الحضانة للأم" in page and "La garde est confiée à la mère" in page
    assert 'version du <bdi dir="ltr">2016-02-04</bdi>' in page
    assert 'صيغة <bdi dir="ltr">2021-07-29</bdi>' in page


def test_which_law_offers_one_button_per_law_and_asks_again(app: AppTest) -> None:
    FakeClient.answer = WHICH_LAW
    button(app, EXAMPLES[3]).click().run()
    button(app, "Code du travail").click().run()
    assert FakeClient.asked[-1] == "Que dit l'article 5 ? (Code du travail)"


def test_rate_limit_and_startup_messages(app: AppTest) -> None:
    FakeClient.error = ApiError(429, "too many", retry_after=30)
    button(app, EXAMPLES[0]).click().run()
    assert app.error[0].value == LABELS["fr"]["rate_limited"].format(seconds=30)
    FakeClient.error = ApiError(503, "loading")
    button(app, EXAMPLES[0]).click().run()
    assert app.error[0].value == LABELS["fr"]["starting"]


def test_the_privacy_line_shows_only_when_questions_go_to_the_llm(
    app: AppTest,
) -> None:
    import streamlit as st

    assert LABELS["fr"]["privacy_llm"] not in markdown(app)
    FakeClient.llm_rewriting = True
    st.cache_data.clear()
    app.run()
    assert "exploitant de ce site" in markdown(app)
    app.sidebar.radio[0].set_value("العربية").run()
    assert "الذي اختاره مشغّل هذا الموقع" in markdown(app)


def test_the_page_names_no_llm_company() -> None:
    companies = ("gemini", "google", "openai", "mistral", "groq", "anthropic", "meta")
    for labels in LABELS.values():
        for text in labels.values():
            assert not any(name in str(text).lower() for name in companies), text


def test_the_privacy_line_covers_every_question_when_the_llm_writes_answers(
    app: AppTest,
) -> None:
    import streamlit as st

    FakeClient.llm_rewriting = FakeClient.llm_answers = True
    st.cache_data.clear()
    app.run()
    assert "Les réponses sont rédigées par" in markdown(app)
    assert "Les questions en darija ou en arabizi" not in markdown(app)


def test_an_extractive_answer_shows_its_notice(app: AppTest) -> None:
    notice = "Réponse extractive : service de génération indisponible."
    FakeClient.answer = {**ANSWER, "extractive": True, "notice": notice}
    button(app, EXAMPLES[0]).click().run()
    assert notice in markdown(app)


def test_client_reads_the_progress_steps_then_the_answer() -> None:
    lines = (
        '{"step": "searching"}\n{"step": "ranking"}\n{"step": "writing"}\n{"answer": {"x": 1}}\n'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/ask/stream"
        return httpx.Response(200, text=lines, headers={"content-type": "application/x-ndjson"})

    steps: list[str] = []
    api = ApiClient("http://api", transport=httpx.MockTransport(handler))
    assert api.ask_steps("q", steps.append) == {"x": 1}
    assert steps == ["searching", "ranking", "writing"]


def test_client_maps_stream_errors() -> None:
    def limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": "too many"}, headers={"Retry-After": "7"})

    api = ApiClient("http://api", transport=httpx.MockTransport(limited))
    with pytest.raises(ApiError) as caught:
        api.ask_steps("q", lambda step: None)
    assert caught.value.status == 429 and caught.value.retry_after == 7

    def cut(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text='{"step": "searching"}\n')

    api = ApiClient("http://api", transport=httpx.MockTransport(cut))
    with pytest.raises(ApiError) as caught:
        api.ask_steps("q", lambda step: None)
    assert caught.value.status == 0


def test_every_progress_step_has_a_label_in_both_languages() -> None:
    for labels in LABELS.values():
        assert {"step_searching", "step_ranking", "step_writing"} <= set(labels)


def test_client_passes_the_articles_found_before_the_answer() -> None:
    found = [{"number": 1, "law_id": "code-du-travail"}]
    lines = (
        '{"step": "searching"}\n{"step": "ranking"}\n'
        + json.dumps({"step": "writing", "found": found})
        + '\n{"answer": {"x": 1}}\n'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=lines, headers={"content-type": "application/x-ndjson"})

    events: list[object] = []
    api = ApiClient("http://api", transport=httpx.MockTransport(handler))
    assert api.ask_steps("q", events.append, lambda f: events.append(("found", f))) == {"x": 1}
    assert events == ["searching", "ranking", ("found", found), "writing"]
    # Without on_found the articles are ignored.
    steps: list[str] = []
    assert api.ask_steps("q", steps.append) == {"x": 1}
    assert steps == ["searching", "ranking", "writing"]


def test_the_articles_found_are_listed_in_the_ui_language() -> None:
    by_id: dict[str, dict[str, Any]] = {str(law["law_id"]): law for law in LAWS}
    shown = found_list([SOURCE], "fr", by_id)
    assert LABELS["fr"]["found"] in shown
    assert "Code de la famille, article 171" in shown and 'dir="ltr"' in shown
    assert 'dir="rtl"' in found_list([SOURCE], "ar", by_id)


def test_asking_on_the_page_still_shows_the_final_answer(app: AppTest) -> None:
    button(app, EXAMPLES[0]).click().run()
    assert not app.exception
    assert LABELS["fr"]["found"] not in markdown(app)  # the early list is replaced
    assert LABELS["fr"]["sources"] in markdown(app)
