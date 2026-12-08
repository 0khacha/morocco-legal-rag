from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from morocco_legal_rag.lang.darija import DarijaAnalysis, Lexicon, LexiconEntry
from morocco_legal_rag.retrieve.llm_rewrite import (
    PROMPTS,
    GeminiRewriter,
    RewriteCache,
    RewriterUnavailableError,
    parse_rewrite,
)
from morocco_legal_rag.retrieve.llm_rewrite import http_post as real_http_post
from morocco_legal_rag.retrieve.rewrite import MockRewriter, rewrite_query

pytestmark = pytest.mark.unit

KEY = "test-key-never-logged"
DARIJA = "واش يقدر الباطرون يجريني بلا سبب؟"
ARABIZI = "wach lpatron y9der yjrini bla sbab?"
GOOD = {
    "language": "darija",
    "msa_query": "هل يجوز للمشغل فصل الأجير دون مبرر مقبول؟",
    "fr_query": "L'employeur peut-il licencier un salarié sans motif valable ?",
    "confidence": 0.9,
}


def response(payload: object) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class FakePost:
    def __init__(self, *results: object) -> None:
        self.results = list(results)
        self.calls: list[tuple[str, dict[str, str], dict[str, Any], float]] = []

    def __call__(
        self, url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        self.calls.append((url, headers, body, timeout))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return response(result)


def lexicon() -> Lexicon:
    def entry(darija: str, msa: str, arabizi: list[str]) -> LexiconEntry:
        return LexiconEntry(
            darija=darija,
            msa=msa,
            fr="-",
            status="reviewed",
            arabizi=arabizi,
            arabizi_status="reviewed",
        )

    return Lexicon(
        entries=[
            entry("واش", "هل", ["wach"]),
            entry("الباطرون", "المشغل", ["patron"]),
            entry("بلا سبب", "دون مبرر مقبول", ["bla sbab"]),
        ]
    )


def rewriter(post: FakePost, tmp_path: Path, **options: Any) -> GeminiRewriter:
    return GeminiRewriter(
        KEY,
        model="gemini-test",
        fallback=MockRewriter(condense=False),
        cache=RewriteCache(tmp_path / "rewrites.jsonl"),
        post=post,
        **options,
    )


def test_darija_is_rewritten_into_msa_and_french_queries(tmp_path: Path) -> None:
    post = FakePost(GOOD)
    darija, rewrite = rewrite_query(DARIJA, lexicon(), rewriter(post, tmp_path))
    assert darija.is_darija
    assert rewrite is not None
    assert rewrite.kinds == ("llm",)
    assert rewrite.text == GOOD["msa_query"]
    assert rewrite.french == GOOD["fr_query"]
    assert rewrite.queries == [GOOD["msa_query"], GOOD["fr_query"]]
    url, headers, body, timeout = post.calls[0]
    assert url.endswith("/models/gemini-test:generateContent")
    assert KEY not in url  # the key travels in a header only
    assert headers["x-goog-api-key"] == KEY
    assert body["contents"][0]["parts"][0]["text"] == DARIJA
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert body["generationConfig"]["temperature"] == 0
    assert timeout == 5.0


def test_with_lexicon_the_lexicon_rewrite_is_searched_too(tmp_path: Path) -> None:
    gemini = rewriter(FakePost(GOOD), tmp_path, with_lexicon=True)
    _, rewrite = rewrite_query(ARABIZI, lexicon(), gemini)
    assert rewrite is not None
    assert rewrite.kinds == ("llm", "arabizi")
    assert rewrite.queries[:2] == [GOOD["msa_query"], GOOD["fr_query"]]
    assert "المشغل" in rewrite.queries[2] and "دون مبرر مقبول" in rewrite.queries[2]
    assert gemini.name == "gemini:gemini-test:v1+lexicon"


def test_french_and_msa_questions_are_not_sent(tmp_path: Path) -> None:
    post = FakePost()
    gemini = rewriter(post, tmp_path)
    for question in ("Mon employeur peut-il me licencier ?", "هل يجوز فصل الأجير؟"):
        assert rewrite_query(question, lexicon(), gemini)[1] is None
    long = "Je travaille depuis cinq ans dans une usine de textile à Tanger et hier " * 2 + "?"
    assert rewrite_query(long, lexicon(), gemini)[1] is None
    assert post.calls == []
    long_post = FakePost(GOOD)
    assert rewrite_query(long, lexicon(), rewriter(long_post, tmp_path / "x", long_questions=True))[
        1
    ]
    assert len(long_post.calls) == 1


def test_rewrites_are_cached_on_disk(tmp_path: Path) -> None:
    post = FakePost(GOOD)
    gemini = rewriter(post, tmp_path)
    first = gemini.rewrite(DARIJA, DarijaAnalysis(is_darija=True))
    # A new rewriter reading the same file makes no call.
    again = rewriter(FakePost(), tmp_path).rewrite(DARIJA, DarijaAnalysis(is_darija=True))
    assert first == again
    assert len(post.calls) == 1
    line = json.loads((tmp_path / "rewrites.jsonl").read_text(encoding="utf-8"))
    assert line["key"] == RewriteCache.key(DARIJA, "gemini-test")
    assert line["rewrite"]["msa_query"] == GOOD["msa_query"]
    assert KEY not in (tmp_path / "rewrites.jsonl").read_text(encoding="utf-8")
    # Another model or prompt version is another key.
    assert RewriteCache.key(DARIJA, "other") != RewriteCache.key(DARIJA, "gemini-test")
    assert set(PROMPTS) == {"v1"}
    assert RewriteCache.key(DARIJA, "gemini-test", "v2") != RewriteCache.key(DARIJA, "gemini-test")


@pytest.mark.parametrize(
    "failure",
    [
        RewriterUnavailableError("timeout after 5 s"),
        RewriterUnavailableError("rate limit (HTTP 429)"),
        RewriterUnavailableError("HTTP 500"),
        "not json",
        {"language": "darija", "msa_query": "", "fr_query": "x", "confidence": 1},
    ],
)
def test_any_failure_falls_back_to_the_lexicon_and_is_logged(
    failure: object, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    gemini = rewriter(FakePost(failure), tmp_path)
    with caplog.at_level(logging.WARNING):
        _, rewrite = rewrite_query(DARIJA, lexicon(), gemini)
    assert rewrite is not None
    assert rewrite.kinds == ("darija", "fallback")
    assert "المشغل" in rewrite.text
    assert gemini.fallbacks == 1
    assert "lexicon rewrite used instead" in caplog.text
    assert KEY not in caplog.text
    assert not (tmp_path / "rewrites.jsonl").exists()  # failures are not cached


def test_parse_rewrite_normalises_and_clamps() -> None:
    parsed = parse_rewrite(
        response({"language": "arabizi", "msa_query": "  a \n b ", "confidence": 3})
    )
    assert parsed == {"language": "arabizi", "msa_query": "a b", "fr_query": "", "confidence": 1.0}
    for bad in ({}, {"candidates": []}, response("[1]"), response({"msa_query": "x"})):
        with pytest.raises(RewriterUnavailableError):
            parse_rewrite(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        ("429", "rate limit (HTTP 429)"),
        ("500", "HTTP 500"),
        ("503", "overloaded (HTTP 503)"),
        ("timeout", "timeout after 5 s"),
        ("url-timeout", "timeout after 5 s"),
        ("refused", "network error (ConnectionRefusedError)"),
    ],
)
def test_http_errors_become_safe_reasons(
    error: str, reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import urllib.error
    import urllib.request

    def urlopen(request: urllib.request.Request, timeout: float) -> None:
        assert KEY not in request.full_url
        if error in ("429", "500", "503"):
            raise urllib.error.HTTPError(request.full_url, int(error), "x", {}, None)  # type: ignore[arg-type]
        if error == "timeout":
            raise TimeoutError
        if error == "url-timeout":
            raise urllib.error.URLError(TimeoutError())
        raise urllib.error.URLError(ConnectionRefusedError())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    # real_http_post was imported before conftest replaced the module's http_post.
    with pytest.raises(RewriterUnavailableError) as raised:
        real_http_post("https://example.invalid/m", {"x-goog-api-key": KEY}, {}, 5.0)
    assert str(raised.value) == reason


def test_a_rate_limit_is_retried_with_backoff_when_waiting_is_allowed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    limit = RewriterUnavailableError("rate limit (HTTP 429)", rate_limited=True)
    waits: list[float] = []
    post = FakePost(limit, limit, limit, GOOD)
    gemini = rewriter(post, tmp_path, rate_limit_wait=60.0, sleep=waits.append)
    with caplog.at_level(logging.WARNING):
        _, rewrite = rewrite_query(DARIJA, lexicon(), gemini)
    assert rewrite is not None and rewrite.kinds == ("llm",)
    assert waits == [2.0, 4.0, 8.0]
    assert gemini.retries == 3 and gemini.fallbacks == 0 and len(post.calls) == 4
    assert "Gemini rate limit (HTTP 429): retry 3 in 8 s" in caplog.text
    assert KEY not in caplog.text


def test_retries_stop_at_the_wait_budget_then_fall_back(tmp_path: Path) -> None:
    limit = RewriterUnavailableError("rate limit (HTTP 429)", rate_limited=True)
    waits: list[float] = []
    gemini = rewriter(FakePost(*[limit] * 10), tmp_path, rate_limit_wait=60.0, sleep=waits.append)
    _, rewrite = rewrite_query(DARIJA, lexicon(), gemini)
    assert rewrite is not None and "fallback" in rewrite.kinds
    assert waits == [2.0, 4.0, 8.0, 16.0, 30.0]  # 60 s in all, the last wait trimmed
    assert gemini.fallbacks == 1


def test_without_a_wait_budget_or_for_other_errors_there_is_no_retry(tmp_path: Path) -> None:
    waits: list[float] = []
    limit = RewriterUnavailableError("rate limit (HTTP 429)", rate_limited=True)
    normal = rewriter(FakePost(limit), tmp_path, sleep=waits.append)  # default: no wait
    assert "fallback" in rewrite_query(DARIJA, lexicon(), normal)[1].kinds  # type: ignore[union-attr]
    timeout = RewriterUnavailableError("timeout after 5 s")
    patient = rewriter(FakePost(timeout), tmp_path, rate_limit_wait=60.0, sleep=waits.append)
    assert "fallback" in rewrite_query(DARIJA, lexicon(), patient)[1].kinds  # type: ignore[union-attr]
    assert waits == []


def test_an_unwritable_cache_file_does_not_fail_the_question(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    blocked = tmp_path / "a-file"
    blocked.write_text("x", encoding="utf-8")
    cache = RewriteCache(blocked / "rewrites.jsonl")  # its folder is a file: cannot write
    with caplog.at_level(logging.WARNING):
        cache.put("k", {"msa_query": "q"})
    assert cache.get("k") == {"msa_query": "q"}
    assert "rewrite cache not written" in caplog.text


def test_an_unknown_prompt_version_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown rewrite prompt"):
        rewriter(FakePost(), tmp_path, prompt="v2")


def test_a_thinking_budget_is_sent_and_kept_apart_in_the_cache(tmp_path: Path) -> None:
    default_post, off_post = FakePost(GOOD), FakePost(GOOD)
    rewriter(default_post, tmp_path).rewrite(DARIJA, DarijaAnalysis(is_darija=True))
    off = rewriter(off_post, tmp_path, thinking_budget=0)
    off.rewrite(DARIJA, DarijaAnalysis(is_darija=True))
    # The model's default sends no thinking config and keeps the old cache key.
    assert "thinkingConfig" not in default_post.calls[0][2]["generationConfig"]
    assert off_post.calls[0][2]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}
    keys = [
        json.loads(line)["key"]
        for line in (tmp_path / "rewrites.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert keys == [
        RewriteCache.key(DARIJA, "gemini-test"),
        RewriteCache.key(DARIJA, "gemini-test", thinking=0),
    ]
    assert keys[0] != keys[1]
