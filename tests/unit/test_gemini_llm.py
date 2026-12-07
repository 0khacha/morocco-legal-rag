from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_generate import HOURS_FR, StubRetriever, chunk

from morocco_legal_rag.config import Settings
from morocco_legal_rag.gemini_http import ENDPOINT, GeminiUnavailableError, http_error
from morocco_legal_rag.generate.answer import Answerer, format_answer
from morocco_legal_rag.generate.gemini import GeminiLLM, GenerationCache, response_text
from morocco_legal_rag.generate.llm import (
    GenerationRequest,
    LLMStopError,
    LLMUnavailableError,
    MockLLM,
    make_llm,
)
from morocco_legal_rag.generate.prompt import ANSWER_PROMPT_VERSION, build_request
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit

KEY = "test-key-never-logged"
FR_ID = "code-du-travail:fr:art-184:p01"
GOOD = {
    "refuse": False,
    "paragraphs": [
        {
            "text": "La durée normale est de 44 heures par semaine.",
            "citations": [{"chunk_id": FR_ID, "quote": "44 heures par semaine"}],
        }
    ],
}
UNCITED = {"refuse": False, "paragraphs": [{"text": "Consultez un avocat.", "citations": []}]}


def reply(answer: dict[str, Any], *, finish: str = "STOP") -> dict[str, Any]:
    """A ``generateContent`` response carrying ``answer`` (with a thought part to skip)."""
    return {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "thinking about it", "thought": True},
                        {"text": json.dumps(answer, ensure_ascii=False)},
                    ]
                },
                "finishReason": finish,
            }
        ],
        "usageMetadata": {
            "promptTokenCount": 900,
            "candidatesTokenCount": 60,
            "thoughtsTokenCount": 200,
        },
    }


class FakePost:
    """Returns the given responses (or raises the given errors) in order; records the calls."""

    def __init__(self, *results: dict[str, Any] | Exception) -> None:
        self.results = list(results)
        self.calls: list[tuple[str, dict[str, str], dict[str, Any], float]] = []

    def __call__(
        self, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        self.calls.append((url, headers, body, timeout))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def llm(post: FakePost, tmp_path: Path, **kwargs: Any) -> GeminiLLM:
    kwargs.setdefault("sleep", lambda seconds: None)
    return GeminiLLM(
        KEY,
        model="gemini-2.5-flash-lite",
        cache=GenerationCache(tmp_path / "generations.jsonl"),
        post=post,
        **kwargs,
    )


def request() -> GenerationRequest:
    from test_generate import excerpts

    return build_request("Quelle est la durée du travail ?", excerpts(), Language.FR)


def test_sends_the_prompts_with_the_schema_and_the_key_in_a_header(tmp_path: Path) -> None:
    post = FakePost(reply(GOOD))
    gemini = llm(post, tmp_path, timeout=12.0, thinking_budget=0)
    req = request()

    text = gemini.generate(req)

    assert json.loads(text) == GOOD  # the thought part is left out
    ((url, headers, body, timeout),) = post.calls
    assert url == ENDPOINT.format(model="gemini-2.5-flash-lite")
    assert KEY not in url and headers["x-goog-api-key"] == KEY
    assert timeout == 12.0
    assert body["systemInstruction"]["parts"][0]["text"] == req.system
    assert body["contents"][0]["parts"][0]["text"] == req.user
    config = body["generationConfig"]
    assert config["temperature"] == 0
    assert config["responseMimeType"] == "application/json"
    assert config["responseSchema"]["required"] == ["refuse", "paragraphs"]
    assert config["thinkingConfig"] == {"thinkingBudget": 0}
    assert gemini.name == f"gemini:gemini-2.5-flash-lite:{ANSWER_PROMPT_VERSION}"
    assert (gemini.usage.prompt, gemini.usage.output, gemini.usage.thoughts) == (900, 60, 200)
    assert gemini.usage_line().startswith("1 Gemini calls (0 retries after a rate limit, 0 failed)")


def test_a_cached_answer_makes_no_call_even_in_a_new_process(tmp_path: Path) -> None:
    first = llm(FakePost(reply(GOOD)), tmp_path)
    text = first.generate(request())

    again = llm(FakePost(), tmp_path)  # reloads the file; any call would fail (no results)
    assert again.generate(request()) == text
    assert again.cache_hits == 1 and again.stats.calls == 0
    row = json.loads((tmp_path / "generations.jsonl").read_text(encoding="utf-8"))
    assert row["generation"]["text"] == text
    assert row["generation"]["model"] == "gemini-2.5-flash-lite"


def test_a_cached_answer_keeps_the_time_of_its_original_call(tmp_path: Path) -> None:
    first = llm(FakePost(reply(GOOD)), tmp_path)
    first.generate(request())
    row = json.loads((tmp_path / "generations.jsonl").read_text(encoding="utf-8"))
    row["generation"]["elapsed_ms"] = 4200  # as if the call had taken 4.2 s
    (tmp_path / "generations.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")

    again = llm(FakePost(), tmp_path)
    again.generate(request())
    assert again.elapsed_ms == 4200 and again.untimed == 0

    del row["generation"]["elapsed_ms"]  # saved before call times were recorded
    (tmp_path / "generations.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    older = llm(FakePost(), tmp_path)
    older.generate(request())
    assert older.elapsed_ms == 0 and older.untimed == 1


def test_the_cache_key_changes_with_model_thinking_budget_and_request(tmp_path: Path) -> None:
    base = llm(FakePost(), tmp_path)
    req = request()
    retry = GenerationRequest(
        req.system, req.user + "\nrejected", req.excerpts, req.answer_language
    )
    keys = {
        base.key(req),
        base.key(retry),
        llm(FakePost(), tmp_path, thinking_budget=0).key(req),
        GeminiLLM(KEY, model="gemini-2.5-flash", cache=GenerationCache(None)).key(req),
    }
    assert len(keys) == 4


TIMEOUT = GeminiUnavailableError("timeout after 30 s")
LIMIT = GeminiUnavailableError("rate limit (HTTP 429)", rate_limited=True)
DAILY = GeminiUnavailableError("daily quota exhausted (HTTP 429)", daily_limit=True)
QUOTA = "GenerateRequestsPer{per}PerProjectPerModel-FreeTier"
RETIRED = GeminiUnavailableError("HTTP 404: model retired", permanent=True)


@pytest.mark.parametrize(
    ("errors", "calls"),
    [
        ([TIMEOUT, TIMEOUT], 2),  # a timeout is retried once
        ([LIMIT], 1),  # a rate limit is retried only within rate_limit_wait (0 here)
    ],
)
def test_no_response_raises_unavailable_and_caches_nothing(
    tmp_path: Path, errors: list[GeminiUnavailableError], calls: int
) -> None:
    post = FakePost(*errors)
    gemini = llm(post, tmp_path)
    with pytest.raises(LLMUnavailableError, match=str(errors[0]).split(" (")[0]):
        gemini.generate(request())
    assert len(post.calls) == calls
    assert gemini.failures == 1 and len(gemini.cache) == 0
    assert not (tmp_path / "generations.jsonl").exists()


def test_a_timeout_is_retried_once_after_a_pause(tmp_path: Path) -> None:
    waits: list[float] = []
    gemini = llm(FakePost(TIMEOUT, reply(GOOD)), tmp_path, sleep=waits.append)
    assert json.loads(gemini.generate(request())) == GOOD
    assert waits == [5.0] and gemini.failures == 0


def test_serving_does_not_retry_a_timeout(tmp_path: Path) -> None:
    waits: list[float] = []
    post = FakePost(TIMEOUT, reply(GOOD))
    gemini = llm(post, tmp_path, sleep=waits.append, transient_retry=False)
    with pytest.raises(LLMUnavailableError):
        gemini.generate(request())
    assert len(post.calls) == 1 and waits == []  # the fallback answers at once


@pytest.mark.parametrize("error", [DAILY, RETIRED])
def test_a_daily_limit_or_a_refused_model_stops_at_once(
    tmp_path: Path, error: GeminiUnavailableError
) -> None:
    post = FakePost(error)
    gemini = llm(post, tmp_path, rate_limit_wait=60.0)
    with pytest.raises(LLMStopError, match=r"gemini-2\.5-flash-lite"):
        gemini.generate(request())
    assert len(post.calls) == 1  # no retry, no wait


@pytest.mark.parametrize(
    ("code", "body", "kind"),
    [
        (
            429,
            json.dumps({"error": {"details": [{"quotaId": QUOTA.format(per="Day")}]}}),
            "daily",
        ),
        (
            429,
            json.dumps({"error": {"details": [{"quotaId": QUOTA.format(per="Minute")}]}}),
            "rate",
        ),
        (503, "", "rate"),
        (
            404,
            '{"error": {"message": "This model models/x is no longer available to new users."}}',
            "permanent",
        ),
        (402, '{"message": "You need a subscription to access this API."}', "permanent"),
        (500, "", "transient"),
    ],
)
def test_http_errors_are_classified(code: int, body: str, kind: str) -> None:
    error = http_error(code, body)
    assert (error.daily_limit, error.rate_limited, error.permanent) == (
        kind == "daily",
        kind == "rate",
        kind == "permanent",
    )
    if code == 404:
        assert "no longer available" in str(error)
    if code == 402:  # Mistral puts the message at the top level
        assert "subscription" in str(error)


def test_a_rate_limit_is_retried_within_the_wait_budget(tmp_path: Path) -> None:
    limit = GeminiUnavailableError("rate limit (HTTP 429)", rate_limited=True)
    waits: list[float] = []
    gemini = llm(
        FakePost(limit, limit, reply(GOOD)), tmp_path, rate_limit_wait=60.0, sleep=waits.append
    )

    gemini.generate(request())

    assert waits == [2.0, 4.0]
    assert gemini.stats.calls == 3 and gemini.stats.retries == 2


def test_response_text_errors() -> None:
    with pytest.raises(GeminiUnavailableError, match="SAFETY"):
        response_text({"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(GeminiUnavailableError, match="MAX_TOKENS"):
        response_text({"candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]})
    truncated = reply(GOOD, finish="MAX_TOKENS")
    assert response_text(truncated)  # returned: enforcement judges it


# --- through the Answerer: enforcement, retry and refusals unchanged ---------------------


def answer_with(post: FakePost, tmp_path: Path):  # type: ignore[no-untyped-def]
    retriever = StubRetriever([chunk(Language.FR, HOURS_FR)], score=0.9)
    gemini = llm(post, tmp_path)
    answer = Answerer(Settings(), retriever, gemini).ask("Quelle est la durée du travail ?")  # type: ignore[arg-type]
    return answer, gemini


def test_a_cited_answer_is_accepted_with_the_printed_quote(tmp_path: Path) -> None:
    answer, gemini = answer_with(FakePost(reply(GOOD)), tmp_path)
    assert not answer.refused
    assert len(answer.attempts) == 1 and not answer.attempts[0].violations
    assert answer.paragraphs[0].text.startswith("La durée normale")
    assert answer.sources[0].printed_quote == "44 heures par semaine"
    assert gemini.stats.calls == 1


def test_a_source_cited_twice_gets_one_marker_and_shows_every_quote(tmp_path: Path) -> None:
    twice = {
        "refuse": False,
        "paragraphs": [
            {
                "text": "La durée est annuelle et hebdomadaire.",
                "citations": [
                    {"chunk_id": FR_ID, "quote": "2288 heures par année"},
                    {"chunk_id": FR_ID, "quote": "44 heures par semaine"},
                ],
            },
            {
                "text": "Elle vise les activités non agricoles.",
                "citations": [{"chunk_id": FR_ID, "quote": "Dans les activités non agricoles"}],
            },
        ],
    }
    answer, _ = answer_with(FakePost(reply(twice)), tmp_path)
    assert [p.sources for p in answer.paragraphs] == [[1], [1]]
    assert len(answer.paragraphs[0].quotes) == 2  # every span kept for key-fact coverage
    source = answer.sources[0]
    assert source.printed_quote == "2288 heures par année"
    assert source.more_quotes == ["44 heures par semaine", "Dans les activités non agricoles"]
    text = format_answer(answer)
    assert "[1][1]" not in text
    assert "   > 44 heures par semaine" in text


def test_a_quote_inside_an_earlier_one_is_not_shown_twice(tmp_path: Path) -> None:
    nested = {
        "refuse": False,
        "paragraphs": [
            {
                "text": "La durée normale est fixée par an ou par semaine.",
                "citations": [{"chunk_id": FR_ID, "quote": HOURS_FR}],
            },
            {
                "text": "Elle est de 44 heures par semaine.",
                "citations": [{"chunk_id": FR_ID, "quote": "44 heures par semaine"}],
            },
        ],
    }
    answer, _ = answer_with(FakePost(reply(nested)), tmp_path)
    assert answer.sources[0].printed_quote == HOURS_FR
    assert answer.sources[0].more_quotes == []
    assert format_answer(answer).count("44 heures par semaine") == 2  # paragraph + quote


def test_an_uncited_answer_is_retried_with_the_reasons_then_accepted(tmp_path: Path) -> None:
    post = FakePost(reply(UNCITED), reply(GOOD))
    answer, _ = answer_with(post, tmp_path)
    assert not answer.refused
    assert [bool(a.violations) for a in answer.attempts] == [True, False]
    retry_user = post.calls[1][2]["contents"][0]["parts"][0]["text"]
    assert "Your previous answer was rejected" in retry_user


def test_two_uncited_answers_are_refused(tmp_path: Path) -> None:
    answer, _ = answer_with(FakePost(reply(UNCITED), reply(UNCITED)), tmp_path)
    assert answer.refused and answer.refusal_kind == "uncited"


def test_the_model_refusal_is_kept(tmp_path: Path) -> None:
    answer, _ = answer_with(FakePost(reply({"refuse": True, "paragraphs": []})), tmp_path)
    assert answer.refused and answer.refusal_kind == "model_refused"


def test_an_unavailable_model_refuses_without_an_answer_retry(tmp_path: Path) -> None:
    post = FakePost(TIMEOUT, TIMEOUT)
    answer, _ = answer_with(post, tmp_path)
    assert answer.refused and answer.refusal_kind == "unavailable"
    assert len(post.calls) == 2  # the provider's one timeout retry; no second answer attempt
    assert answer.attempts[0].violations == ["unavailable: timeout after 30 s"]
    assert "indisponible" in answer.message
    assert [s.article_number for s in answer.sources] == ["184"]


# --- choosing the provider -----------------------------------------------------------------


def test_make_llm_defaults_to_mock_and_builds_gemini_from_settings(tmp_path: Path) -> None:
    assert isinstance(make_llm(Settings()), MockLLM)
    settings = Settings(
        llm_provider="gemini",
        gemini_api_key=KEY,
        gemini_answer_model="gemini-2.5-flash-lite",
        gemini_answer_thinking_budget=0,
        generation_cache=tmp_path / "g.jsonl",
    )
    gemini = make_llm(settings)
    assert isinstance(gemini, GeminiLLM)
    assert gemini.model == "gemini-2.5-flash-lite" and gemini.thinking_budget == 0
    assert gemini.cache.path == tmp_path / "g.jsonl"
    # A fault mode demonstrates enforcement: always MockLLM.
    faulty = make_llm(settings, "missing_citation")
    assert isinstance(faulty, MockLLM) and faulty.fault == "missing_citation"


def test_gemini_answers_need_a_key() -> None:
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(llm_provider="gemini")


def test_the_default_client_is_blocked_in_tests(tmp_path: Path) -> None:
    gemini = GeminiLLM(KEY, model="m", cache=GenerationCache(None))
    with pytest.raises(AssertionError, match="never call the Gemini API"):
        gemini.generate(request())
