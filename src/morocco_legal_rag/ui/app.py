"""The Streamlit page: ``streamlit run src/morocco_legal_rag/ui/app.py`` (or ``mlrag ui``).

A thin client over the API (``API_URL``, default the local ``API_PORT``, 8010): it never loads
a model. Labels switch between French and Arabic; Arabic answers, quotes and articles are
shown right to left with an Arabic font. Each source can be opened to read the article in
Arabic and French side by side.
"""

from __future__ import annotations

import os
from typing import Any, Literal

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from morocco_legal_rag.ui.client import ApiClient, ApiError
from morocco_legal_rag.ui.render import (
    CSS,
    RTL_PAGE_CSS,
    banner,
    block,
    found_list,
    paragraph,
    source_title,
    with_law,
)
from morocco_legal_rag.ui.texts import EXAMPLES, LABELS, UiLanguage

API_URL = os.environ.get("API_URL") or f"http://127.0.0.1:{os.environ.get('API_PORT', '8010')}"


@st.cache_resource
def client() -> ApiClient:
    """One HTTP client per UI process."""
    return ApiClient(API_URL)


@st.cache_data(ttl=600, show_spinner=False)
def indexed_laws() -> list[dict[str, Any]]:
    """The indexed texts (empty while the API is starting)."""
    try:
        return client().laws()
    except ApiError:
        return []


@st.cache_data(ttl=60, show_spinner=False)
def llm_use() -> Literal["answers", "rewriting"] | None:
    """What the API sends to the configured LLM provider (None while starting).

    ``answers``: every question with its articles; ``rewriting``: Darija and Arabizi ones.
    """
    try:
        ready = client().ready()
    except ApiError:
        return None
    if ready.get("llm_answers"):
        return "answers"
    return "rewriting" if ready.get("llm_rewriting") else None


def error_text(error: ApiError, ui: UiLanguage) -> str:
    """A user-facing message for an API error."""
    labels = LABELS[ui]
    if error.status == 429:
        return labels["rate_limited"].format(seconds=error.retry_after or 60)
    if error.status == 503:
        return labels["starting"]
    if error.status == 0:
        return labels["unreachable"]
    return labels["error"].format(detail=error.detail)


def ask(question: str, ui: UiLanguage) -> None:
    """Ask the API, showing "in queue" while another question is being answered."""
    labels = LABELS[ui]
    try:
        busy = bool(client().queue().get("busy"))
    except ApiError:
        busy = False
    early = st.empty()
    with st.status(labels["queued"] if busy else labels["thinking"]) as status:
        shown = {"found": False}

        def show_step(step: str) -> None:
            key = "step_checking" if step == "writing" and shown["found"] else f"step_{step}"
            status.update(label=labels.get(key, labels["thinking"]))

        def show_found(found: list[dict[str, Any]]) -> None:
            shown["found"] = True
            show_found_articles(early, found, ui)

        try:
            st.session_state["answer"] = client().ask_steps(question, show_step, show_found)
            st.session_state["error"] = None
        except ApiError as error:
            st.session_state["answer"] = None
            st.session_state["error"] = error_text(error, ui)
        status.update(state="complete")
    early.empty()
    st.session_state["opened"] = None


def show_found_articles(place: DeltaGenerator, found: list[dict[str, Any]], ui: UiLanguage) -> None:
    """The articles retrieval found, shown while the answer is written and checked."""
    laws = {law["law_id"]: law for law in indexed_laws()}
    place.markdown(found_list(found, ui, laws), unsafe_allow_html=True)


def show_article(law_id: str, number: str, ui: UiLanguage) -> None:
    """The article in Arabic and French, side by side."""
    try:
        article = client().article(law_id, number)
    except ApiError as error:
        st.warning(error_text(error, ui))
        return
    versions = {v["language"]: v for v in article["versions"]}
    columns = st.columns(len(versions) or 1)
    present = [lang for lang in ("ar", "fr") if lang in versions]
    for column, language in zip(columns, present, strict=False):
        version = versions[language]
        title = article["title_ar"] if language == "ar" else article["title_fr"]
        label = version["version_label_ar"] if language == "ar" else version["version_label_fr"]
        heading = (
            f"{title}، المادة {article['article_number']} ({label})"
            if language == "ar"
            else f"{title}, article {article['article_number']} ({label})"
        )
        with column:
            st.markdown(block(heading, version["direction"]), unsafe_allow_html=True)
            st.markdown(block(version["text"], version["direction"]), unsafe_allow_html=True)


def show_answer(answer: dict[str, Any], ui: UiLanguage) -> None:
    """The answer (or refusal), its warnings and its sources."""
    labels = LABELS[ui]
    direction = answer["direction"]
    if answer.get("understood_as"):
        st.markdown(
            block(answer["understood_as"], direction, style="small"), unsafe_allow_html=True
        )
    if answer.get("notice"):
        st.markdown(block(answer["notice"], direction, style="note"), unsafe_allow_html=True)
    if answer["refused"] and answer["message"]:
        st.markdown(block(answer["message"], direction), unsafe_allow_html=True)
    for number, laws in answer["ambiguous_articles"].items():
        st.markdown(f"**{labels['which_law']}**")
        for column, law in zip(st.columns(len(laws)), laws, strict=True):
            title = law["title_ar"] if ui == "ar" else law["title_fr"]
            if column.button(title, key=f"law-{number}-{law['law_id']}"):
                st.session_state["pending"] = with_law(answer["question"], title)
                st.rerun()
    for p in answer["paragraphs"]:
        st.markdown(paragraph(p["text"], p["sources"], direction), unsafe_allow_html=True)
    if answer["warnings"]:
        st.markdown(f"**{labels['warnings']}**")
        for warning in answer["warnings"]:
            st.markdown(block(warning, direction), unsafe_allow_html=True)
    if answer["personal_note"]:
        st.markdown(block(answer["personal_note"], direction, style="note"), unsafe_allow_html=True)
    if answer.get("french_note"):
        st.markdown(block(answer["french_note"], "ltr", style="note"), unsafe_allow_html=True)
    if answer["sources"]:
        st.markdown(f"**{labels['sources']}**")
    laws = {law["law_id"]: law for law in indexed_laws()}
    for source in answer["sources"]:
        with st.expander(source_title(source, ui, laws)):
            if source["quote"]:
                st.markdown(
                    block(source["quote"], source["direction"], quote=True),
                    unsafe_allow_html=True,
                )
            key = (source["law_id"], source["article_number"])
            opened = st.session_state.get("opened") == key
            if st.button(
                labels["close"] if opened else labels["open"],
                key=f"open-{source['number']}",
            ):
                st.session_state["opened"] = None if opened else key
                st.rerun()
            if opened:
                show_article(*key, ui)
    st.markdown(block(answer["disclaimer"], direction, style="small"), unsafe_allow_html=True)


def main() -> None:
    """The page."""
    st.set_page_config(page_title="Droit marocain / القانون المغربي", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    choice = st.sidebar.radio(
        "Langue / اللغة", ["Français", "العربية"], key="ui_language", horizontal=True
    )
    ui: UiLanguage = "ar" if choice == "العربية" else "fr"
    if ui == "ar":
        st.markdown(RTL_PAGE_CSS, unsafe_allow_html=True)
    labels = LABELS[ui]
    laws = indexed_laws()
    if laws:
        st.sidebar.markdown(f"**{labels['laws']}**")
        for law in laws:
            st.sidebar.markdown(f"- {law['title_ar'] if ui == 'ar' else law['title_fr']}")

    st.title(labels["title"])
    st.markdown(banner(ui, privacy=llm_use()), unsafe_allow_html=True)

    st.markdown(f"**{labels['examples']}**")
    columns = st.columns(4)
    for number, example in enumerate(EXAMPLES):
        if columns[number % len(columns)].button(example, key=f"example-{number}"):
            st.session_state["pending"] = example

    pending = st.session_state.pop("pending", None)
    if pending:
        st.session_state["question"] = pending
    question = st.text_area(labels["question"], key="question", height=90)
    if st.button(labels["ask"], type="primary") and question.strip():
        pending = question.strip()
    if pending:
        ask(pending, ui)

    if st.session_state.get("error"):
        st.error(st.session_state["error"])
    if st.session_state.get("answer"):
        show_answer(st.session_state["answer"], ui)


main()
