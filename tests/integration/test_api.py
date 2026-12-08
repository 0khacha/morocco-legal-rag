"""The FastAPI service on the fixture index with fake models (no model download)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_retrieval import data_dir  # noqa: F401  # the fixture chunks and fake index

from morocco_legal_rag.api.app import Service, close_service, create_app, load_service
from morocco_legal_rag.config import Settings

pytestmark = pytest.mark.integration


def base_settings(data: Path, **overrides: object) -> Settings:
    """Settings on the fixture data (the fake index paths are derived by load_service)."""
    return Settings(
        data_dir=data, qdrant_path=data / "qdrant", index_dir=data / "index", **overrides
    )


@pytest.fixture(scope="module")
def service(data_dir: Path) -> Iterator[Service]:  # noqa: F811 (pytest fixture)
    loaded = load_service(base_settings(data_dir), fake=True)
    yield loaded
    close_service(loaded)


@pytest.fixture
def client(service: Service) -> Iterator[TestClient]:
    with TestClient(create_app(service=service)) as test_client:
        yield test_client


def test_health_and_ready(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready").json()
    assert ready["status"] == "ready"
    assert ready["laws"] == ["code-du-travail"]
    assert ready["fake_models"] is True
    assert ready["llm_rewriting"] is False  # no GEMINI_API_KEY in tests
    assert ready["llm_answers"] is False and ready["answer_model"] is None
    assert ready["chunks"] > 0


def test_laws_list_titles_and_user_facing_version_labels(client: TestClient) -> None:
    (law,) = client.get("/laws").json()
    assert law["law_id"] == "code-du-travail"
    assert law["title_fr"] == "Code du travail" and law["title_ar"] == "مدونة الشغل"
    assert law["languages"] == ["ar", "fr"]
    assert law["versions"]["ar"]["fr"] == "version du 2026-07-16"
    assert "TODO" not in str(law)


def test_without_an_index_the_app_starts_and_says_why(tmp_path: Path) -> None:
    broken = load_service(base_settings(tmp_path), fake=True)
    with TestClient(create_app(service=broken)) as test_client:
        assert test_client.get("/health").status_code == 200
        response = test_client.get("/ready")
        assert response.status_code == 503
        assert "no index" in response.json()["detail"]
        assert test_client.get("/laws").status_code == 503
    close_service(broken)


# --- /ask, /articles, /queue, /search ---------------------------------------------------------

import dataclasses  # noqa: E402

from morocco_legal_rag.api.ratelimit import RateLimiter  # noqa: E402


def test_ask_returns_an_answer_with_its_sources(client: TestClient) -> None:
    response = client.post(
        "/ask", json={"question": "Quelle est la durée normale du travail par semaine ?"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["answer_language"] == "fr" and body["direction"] == "ltr"
    assert body["refused"] is False, body["message"]
    assert body["paragraphs"] and body["sources"]
    cited = body["sources"][0]
    assert cited["law_id"] == "code-du-travail" and cited["quote"]
    assert cited["version_label"] == "version du 2011-10-26"  # the French text's version
    assert body["disclaimer"]
    # No key in tests: the extractive fallback answers, and says so.
    assert body["extractive"] is True
    assert body["notice"].startswith("Réponse extractive : service de génération indisponible")
    assert "TODO" not in response.text
    # Writing and checking the answer is timed with the retrieval stages.
    assert body["timings_ms"]["generation"] >= 0 and "rerank" in body["timings_ms"]


def test_ask_refuses_with_a_reason(client: TestClient) -> None:
    body = client.post("/ask", json={"question": "Comment renouveler mon passeport ?"}).json()
    assert body["refused"] is True
    assert body["refusal_kind"] in {"not_found", "out_of_scope"}
    assert body["message"]
    assert body["sources"] == [] or all(s["quote"] is None for s in body["sources"])


def test_arabic_answers_are_marked_right_to_left(client: TestClient) -> None:
    body = client.post("/ask", json={"question": "ما هي مدة الشغل العادية في الأسبوع؟"}).json()
    assert body["answer_language"] == "ar" and body["direction"] == "rtl"
    assert all(
        s["direction"] == ("rtl" if s["language"] == "ar" else "ltr") for s in body["sources"]
    )


def test_ask_validates_the_question(client: TestClient) -> None:
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "x" * 1001}).status_code == 422
    assert client.post("/ask", json={}).status_code == 422


def test_ask_is_rate_limited_per_client(client: TestClient) -> None:
    client.app.state.limiter = RateLimiter(2)  # type: ignore[attr-defined]
    question = {"question": "durée du travail"}
    assert client.post("/ask", json=question).status_code == 200
    assert client.post("/ask", json=question).status_code == 200
    limited = client.post("/ask", json=question)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1


def test_open_an_article_in_both_languages(client: TestClient) -> None:
    body = client.get("/articles/code-du-travail/39").json()
    assert body["article_number"] == "39" and body["title_fr"] == "Code du travail"
    languages = {v["language"]: v for v in body["versions"]}
    assert set(languages) == {"ar", "fr"}
    assert languages["ar"]["direction"] == "rtl" and languages["ar"]["text"]
    assert languages["fr"]["version_label_fr"] == "version du 2011-10-26"
    assert client.get("/articles/code-du-travail/99999").status_code == 404
    assert client.get("/articles/code-du-travail/abc").status_code == 404


def test_queue_is_idle_between_questions(client: TestClient) -> None:
    assert client.get("/queue").json() == {"busy": False, "waiting": 0}


def test_search_is_only_served_when_debugging(service: Service) -> None:
    with TestClient(create_app(service=service)) as off:
        assert off.post("/search", json={"query": "durée du travail"}).status_code == 404
    debug = dataclasses.replace(
        service, settings=service.settings.model_copy(update={"debug_search": True})
    )
    with TestClient(create_app(service=debug)) as on:
        hits = on.post("/search", json={"query": "durée du travail", "top_k": 3}).json()
        assert 1 <= len(hits) <= 3 + 3  # top 3, plus Arabic texts of outdated French hits
        assert {"chunk_id", "law_id", "article_number", "score", "snippet"} <= set(hits[0])


def test_search_is_never_served_on_a_space(
    service: Service, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SPACE_ID", "someone/demo")
    debug = dataclasses.replace(
        service, settings=service.settings.model_copy(update={"debug_search": True})
    )
    with TestClient(create_app(service=debug)) as on_space:
        assert on_space.post("/search", json={"query": "durée du travail"}).status_code == 404


# --- answer cache, streamed progress ----------------------------------------------------------

import json  # noqa: E402

from morocco_legal_rag.api.app import AnswerCache  # noqa: E402


def test_a_repeated_question_is_answered_from_the_cache(client: TestClient) -> None:
    first = client.post("/ask", json={"question": "Quelle est la durée du congé annuel ?"}).json()
    again = client.post("/ask", json={"question": "  quelle est la durée du CONGÉ annuel ? "})
    body = again.json()
    assert first["cached"] is False and body["cached"] is True
    assert body["question"] == "quelle est la durée du CONGÉ annuel ?"  # as typed this time
    assert body["sources"] == first["sources"] and body["refused"] == first["refused"]


def test_the_answer_cache_is_bounded_and_can_be_off() -> None:
    from morocco_legal_rag.api.schemas import AskResponse

    def made(question: str) -> AskResponse:
        return AskResponse.model_construct(question=question, cached=False)

    cache = AnswerCache(2)
    for question in ("a", "b", "c"):
        cache.put(question, made(question))
    assert cache.get("a") is None  # least recently used, dropped
    assert cache.get("B") is not None and cache.get("c") is not None
    off = AnswerCache(0)
    off.put("a", made("a"))
    assert off.get("a") is None


def test_the_stream_sends_the_steps_then_the_answer(client: TestClient) -> None:
    question = {"question": "Quel est le préavis de licenciement ?"}
    with client.stream("POST", "/ask/stream", json=question) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/x-ndjson")
        lines = [json.loads(line) for line in response.iter_lines() if line]
    assert [x["step"] for x in lines[:-1]] == ["searching", "ranking", "writing"]
    answer = lines[-1]["answer"]
    assert answer["question"] == question["question"] and answer["cached"] is False
    with client.stream("POST", "/ask/stream", json=question) as response:
        cached = [json.loads(line) for line in response.iter_lines() if line]
    assert len(cached) == 1 and cached[0]["answer"]["cached"] is True


def test_the_stream_checks_the_question_like_ask(client: TestClient) -> None:
    assert client.post("/ask/stream", json={"question": "x" * 1001}).status_code == 422


# --- latency probe -----------------------------------------------------------------------------

from morocco_legal_rag.api import probe  # noqa: E402


def test_the_probe_is_off_unless_asked() -> None:
    assert probe.probe_path("") is None and probe.probe_path("0") is None
    assert probe.probe_path("1") == probe.DEFAULT_QUESTIONS
    assert probe.probe_path("q.jsonl") == Path("q.jsonl")


def test_the_probe_times_each_stage_twice_and_logs_no_question(
    service: Service, caplog: pytest.LogCaptureFixture
) -> None:
    questions = [
        {"id": "q1", "language": "fr", "question": "durée du travail par semaine"},
        {"id": "q2", "language": "ar", "question": "مدة الشغل العادية"},
    ]
    with caplog.at_level("INFO", logger="morocco_legal_rag.api.probe"):
        rows = probe.run_probe(service, questions)
    assert [(r["pass"], r["id"]) for r in rows] == [
        ("first", "q1"),
        ("first", "q2"),
        ("repeat", "q1"),
        ("repeat", "q2"),
    ]
    assert {"total", "rewrite", "embed", "retrieval", "rerank", "answer"} <= set(rows[0])
    assert rows[0]["group"] == "fr/ar"
    first, _repeat = probe.summary(rows)
    assert first["pass"] == "first" and first["n"] == 2 and "median" in first["rerank"]  # type: ignore[operator]
    assert "durée" not in caplog.text and "مدة" not in caplog.text


def test_the_shipped_probe_questions_cover_every_language(repo_root: Path) -> None:
    questions = probe.load_questions(repo_root / probe.DEFAULT_QUESTIONS)
    assert len(questions) == 20
    assert {q["language"] for q in questions} == {"fr", "ar", "darija", "arabizi"}


def _stream(service: Service, question: str) -> list[dict[str, Any]]:
    """The JSON lines of /ask/stream on a fresh app (empty answer cache)."""
    body = {"question": question}
    with (
        TestClient(create_app(service=service)) as test_client,
        test_client.stream("POST", "/ask/stream", json=body) as response,
    ):
        return [json.loads(line) for line in response.iter_lines() if line]


def test_the_stream_sends_the_articles_found_before_the_answer(service: Service) -> None:
    question = "Quelle est la durée normale du travail par semaine ?"
    lines = _stream(service, question)
    writing = lines[-2]
    assert writing["step"] == "writing"
    found = writing["found"]
    assert found and all(f["quote"] is None for f in found)
    assert [f["number"] for f in found] == list(range(1, len(found) + 1))
    assert len({(f["law_id"], f["article_number"], f["language"]) for f in found}) == len(found)
    answer = lines[-1]["answer"]
    cited = {(s["law_id"], s["article_number"]) for s in answer["sources"] if s["quote"]}
    assert cited <= {(f["law_id"], f["article_number"]) for f in found}
    # A refusal at the gate shows nothing early.
    refused = _stream(service, "xyzzy plugh")
    assert refused[-1]["answer"]["refused"] is True
    assert all("found" not in line for line in refused)
    # SOURCES_FIRST=false: the plain steps.
    late = dataclasses.replace(
        service, settings=service.settings.model_copy(update={"sources_first": False})
    )
    plain = _stream(late, question)
    assert all("found" not in line for line in plain[:-1])
