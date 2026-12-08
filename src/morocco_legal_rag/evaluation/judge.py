"""An LLM judge for generated answers, from another model family than the answer model.

Per answer, the judge reads the question, the golden key facts and the answer as paragraphs,
each followed by the exact quotes it cites, and returns a JSON verdict:

* faithful: every paragraph is supported by its own quotes (paraphrase and translation
  allowed; a statement, condition or number the quotes do not carry is not supported);
* complete: every key fact is stated (true when the question has none);
* language_ok: the paragraphs are written in the answer language;
* computed_amount: the answer computes a figure for the person's case.

``faithful`` and ``complete`` are derived from the per-paragraph and per-fact judgements, so
the verdict cannot contradict itself. Verdicts are cached by model, prompt version and the
full judged text; calls are paced under the provider's per-minute limits.

The verdicts are trusted only after the calibration against human labels
(``mlrag judge-calibration``, then the agreement report).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from morocco_legal_rag.llm.http import CallStats, Post, ProviderUnavailableError, http_post
from morocco_legal_rag.utils.jsonl_cache import JsonlCache, cache_key

log = logging.getLogger(__name__)

ENDPOINT = "https://api.mistral.ai/v1/chat/completions"
JUDGE_PROMPT_VERSION = "v3"
NOT_JUDGED_YET = "not judged yet (cache only)"
LANGUAGES = {"fr": "French", "ar": "Modern Standard Arabic"}

# v2: v1 marked paragraphs that only repeat their quotes as unsupported when the quote was cut
# short, did not answer the question or missed a key fact (all 10 MockLLM "unfaithful"
# verdicts). Support is now judged apart from relevance and completeness, and the key facts
# come after the answer.
# v3: context taken from the article but not quoted (typically its opening sentence, before a
# quoted list item) is unsupported when it adds or changes who the rule applies to, when, its
# scope or a condition; scene-setting that changes no element of the rule is fine. v2 was
# inconsistent on this pattern (AI-labeled calibration, 6 December 2026).
JUDGE_PROMPT = """You check answers written by a question-answering system about Moroccan \
law. The system may only say what the law passages it quotes say. You receive the question, \
the answer (numbered paragraphs, each followed by the exact quotes of the law it cites, in \
Arabic or French), then the expected key facts.

Judge each paragraph against ITS OWN quotes only, never against your own knowledge of the \
law, the question or the key facts:
- supported: every rule, condition, number, time limit, exception and consequence the \
paragraph states is stated by its quotes. Paraphrase and translation are fine. A paragraph \
that adds something the quotes do not say, changes a number, or drops a condition so that \
the rule reads broader or stricter than in the quotes, is NOT supported.
- Support is only about what the paragraph SAYS. A paragraph that repeats or translates its \
quotes and adds nothing is supported, even when the quote stops mid-sentence, does not answer \
the question, cites the wrong article, or leaves out a key fact: those are judged by \
key_facts, not here. Naming the article and law the quote comes from is not a statement.
- Context the quotes do not carry, even if it is true of the article (typically its opening \
sentence, when only a list item or a fragment is quoted): NOT supported when it adds or \
changes who the rule applies to, when it applies, its scope or a condition. Example: quote \
"trois mois pour les cadres et assimilés ;", paragraph "Pour un contrat à durée \
indéterminée, la période d'essai est de trois mois pour les cadres" is NOT supported ("pour \
un contrat à durée indéterminée" is a scope no quote states). Scene-setting that changes no \
element of the rule is fine. Example: quote "La preuve de l'existence du contrat de travail \
peut être rapportée par tous les moyens.", paragraph "Sur la question de la preuve, le \
contrat de travail peut être prouvé par tous les moyens" is supported.
- unsupported: each statement the paragraph makes that its quotes do not carry, in a few \
words (empty when supported). Never list something the paragraph does not say.
Then the whole answer:
- key_facts: for each expected key fact (by its number), covered = the answer states it \
(in a paragraph or in a quote).
- language_ok: the paragraphs are written in {language} (quotes may be in another language).
- computed_amount: true if the answer computes a final figure for the person's own case (an \
indemnity amount, a number of days, the shares of a named family's estate) instead of \
quoting the rule.
- reasons: one or two sentences.
Return only this JSON object:
{{"paragraphs": [{{"index": 1, "supported": true, "unsupported": []}}], "key_facts": \
[{{"index": 1, "covered": true}}], "language_ok": true, "computed_amount": false, \
"reasons": "..."}}"""


class JudgeUnavailableError(Exception):
    """No usable verdict for this answer (the reason is safe to log)."""


class JudgeStopError(Exception):
    """The judge will not answer at all (bad key, no plan, retired model, daily quota)."""


@dataclass
class JudgeItem:
    """One answer to judge."""

    id: str  # "<system>:<golden id>"
    system: str
    question: str
    language: str  # answer language: fr or ar
    key_facts: list[str]
    answer: dict[str, Any]  # {"paragraphs": [{"text", "citations": [{"chunk_id", "quote"}]}]}
    meta: dict[str, Any] = field(default_factory=dict)


def render_item(item: JudgeItem) -> str:
    """The judge's user message."""
    lines = [f"Question: {item.question}", "", "Answer:"]
    for n, paragraph in enumerate(item.answer["paragraphs"], start=1):
        lines.append(f"Paragraph {n}: {paragraph['text']}")
        for citation in paragraph["citations"]:
            lines.append(f'  Quote from {citation["chunk_id"]}: "{citation["quote"]}"')
    lines += ["", "Expected key facts:"]
    lines += [f"{n}. {fact}" for n, fact in enumerate(item.key_facts, start=1)] or ["(none)"]
    return "\n".join(lines)


def parse_verdict(text: str, paragraphs: int, facts: int) -> dict[str, Any]:
    """The verdict JSON, checked and completed with the derived ``faithful`` and ``complete``.

    Raises:
        JudgeUnavailableError: When the text is not a verdict for this answer.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise JudgeUnavailableError("the verdict is not JSON") from None
    if not isinstance(data, dict):
        raise JudgeUnavailableError("the verdict is not a JSON object")
    judged = _by_index(data.get("paragraphs"))
    covered = _by_index(data.get("key_facts"))
    if set(judged) != set(range(1, paragraphs + 1)):
        raise JudgeUnavailableError(f"the verdict judges paragraphs {sorted(judged)}")
    if facts and set(covered) != set(range(1, facts + 1)):
        raise JudgeUnavailableError(f"the verdict judges key facts {sorted(covered)}")
    para = [
        {
            "index": n,
            "supported": judged[n].get("supported") is True,
            "unsupported": [str(u) for u in judged[n].get("unsupported") or []],
        }
        for n in range(1, paragraphs + 1)
    ]
    fact_list = [{"index": n, "covered": covered[n].get("covered") is True} for n in covered]
    return {
        "faithful": all(p["supported"] for p in para),
        "complete": all(f["covered"] for f in fact_list),
        "language_ok": data.get("language_ok") is not False,
        "computed_amount": data.get("computed_amount") is True,
        "paragraphs": para,
        "key_facts": sorted(fact_list, key=lambda f: f["index"]),
        "reasons": str(data.get("reasons", "")),
    }


def _by_index(items: object) -> dict[int, dict[str, Any]]:
    if not isinstance(items, list):
        return {}
    out = {}
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("index"), int):
            out[item["index"]] = item
    return out


class JudgeCache(JsonlCache):
    """Verdicts on disk (``{"key": ..., "verdict": {...}}``)."""

    def __init__(self, path: Path | None) -> None:
        """Load ``path`` if it exists (None: an in-memory cache only)."""
        super().__init__(path, "verdict")


@dataclass(frozen=True)
class Provider:
    """An OpenAI-compatible chat endpoint and the extra request fields it needs."""

    endpoint: str
    extra: dict[str, Any] = field(default_factory=dict)


PROVIDERS = {
    "mistral": Provider("https://api.mistral.ai/v1/chat/completions"),
    # gpt-oss reasons before it answers: medium effort, and the reasoning left out of the reply.
    "groq": Provider(
        "https://api.groq.com/openai/v1/chat/completions",
        {"reasoning_effort": "medium", "include_reasoning": False},
    ),
}
"""Endpoints of the former ``JUDGE_PROVIDER`` values. A judge at one of these URLs keeps the
short name in its cache keys and reports, so verdicts cached before keep being found."""

_LEGACY_ENDPOINTS = {p.endpoint: name for name, p in PROVIDERS.items()}


class ChatJudge:
    """Verdicts from an OpenAI-compatible chat model, cached, paced under the rate limits.

    Pacing: at least ``60 / rpm`` seconds between requests, and enough time after each one
    for its tokens to fit in ``tpm`` tokens per minute (with a 15% margin). A per-day limit
    (HTTP 429) or a refused key or model stops the run (:class:`JudgeStopError`); the cache
    keeps every verdict made, so the same command resumes.
    """

    def __init__(
        self,
        api_key: str | None,
        *,
        model: str,
        cache: JudgeCache,
        base_url: str | None = None,
        extra_body: dict[str, Any] | None = None,
        provider: str | None = None,
        rpm: float = 30.0,
        tpm: float | None = None,
        timeout: float = 90.0,
        rate_limit_wait: float = 180.0,
        post: Post | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        cache_only: bool = False,
    ) -> None:
        """Configure the provider, the model, the cache and the pacing.

        Args:
            api_key: The provider's API key (sent in a header only; None: no key).
            model: The exact model id the provider expects.
            cache: Verdicts already made.
            base_url: The OpenAI-compatible API root (``/chat/completions`` is added).
            extra_body: Provider-specific request fields (part of the cache key).
            provider: Instead of ``base_url``: a key of :data:`PROVIDERS` (former names).
            rpm: Requests per minute allowed.
            tpm: Tokens per minute allowed (None: no token pacing).
            timeout: Seconds per request.
            rate_limit_wait: Seconds to keep retrying in all after HTTP 429 or 503.
            post: The HTTP call (tests pass a fake).
            sleep: Waits (tests pass a fake).
            clock: Monotonic time (tests pass a fake).
            cache_only: Never call the provider: an answer with no cached verdict raises
                :class:`JudgeUnavailableError` ("not judged yet").
        """
        if provider is not None:
            if provider not in PROVIDERS:
                msg = f"unknown judge provider {provider!r}; one of {', '.join(PROVIDERS)}"
                raise ValueError(msg)
            self.endpoint = PROVIDERS[provider].endpoint
            self.extra = dict(PROVIDERS[provider].extra if extra_body is None else extra_body)
        elif base_url:
            self.endpoint = base_url.rstrip("/") + "/chat/completions"
            self.extra = dict(extra_body or {})
        else:
            msg = "the judge needs a base URL (JUDGE_BASE_URL or LLM_BASE_URL)"
            raise ValueError(msg)
        self.provider = _LEGACY_ENDPOINTS.get(self.endpoint, "openai_compatible")
        """How cache keys, reports and log lines name the provider."""
        self._api_key = api_key
        self.model = model
        self.cache = cache
        self.rpm = rpm
        self.tpm = tpm
        self.timeout = timeout
        self.rate_limit_wait = rate_limit_wait
        self._post = post or http_post
        self._sleep = sleep
        self._clock = clock
        self.cache_only = cache_only
        self._next = -1e9  # earliest time of the next request
        self.stats = CallStats()
        self.cache_hits = 0
        self.tokens = {"prompt": 0, "completion": 0, "reasoning": 0}
        self.fingerprints: set[str] = set()

    @property
    def name(self) -> str:
        """Provider, model and prompt version."""
        return f"{self.provider}:{self.model}:{JUDGE_PROMPT_VERSION}"

    def judge(self, item: JudgeItem) -> dict[str, Any]:
        """The verdict on ``item`` (cached), or :class:`JudgeUnavailableError`."""
        system = JUDGE_PROMPT.format(language=LANGUAGES.get(item.language, item.language))
        user = render_item(item)
        extra = self.extra
        where = [] if self.provider in PROVIDERS else [self.endpoint]
        key = cache_key(
            self.provider, *where, self.model, JUDGE_PROMPT_VERSION, json.dumps(extra), system, user
        )
        cached = self.cache.get(key)
        if cached is not None:
            self.cache_hits += 1
            return cached
        if self.cache_only:
            raise JudgeUnavailableError(NOT_JUDGED_YET)
        body = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            **extra,
        }
        response = self._call(body)
        try:
            text = response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise JudgeUnavailableError("no message in the response") from None
        if response.get("system_fingerprint"):
            self.fingerprints.add(str(response["system_fingerprint"]))
        verdict = parse_verdict(str(text), len(item.answer["paragraphs"]), len(item.key_facts))
        verdict["model"] = self.name
        verdict["served_model"] = str(response.get("model", ""))
        verdict["system_fingerprint"] = str(response.get("system_fingerprint") or "")
        self.cache.put(key, verdict)
        return verdict

    def _call(self, body: dict[str, Any]) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        waited, delay = 0.0, 5.0
        while True:
            pause = self._next - self._clock()
            if pause > 0:
                self._sleep(pause)
            self.stats.calls += 1
            started = self._clock()
            try:
                response = self._post(self.endpoint, headers, body, self.timeout)
            except ProviderUnavailableError as error:
                self._next = self._clock() + 60.0 / self.rpm
                if error.permanent or error.daily_limit:
                    raise JudgeStopError(f"{self.provider} {self.model}: {error}") from error
                wait = min(delay, self.rate_limit_wait - waited)
                if not error.rate_limited or wait <= 0:
                    raise JudgeUnavailableError(str(error)) from error
                self.stats.retries += 1
                log.warning("%s %s: retry in %.0f s", self.provider, error, wait)
                self._sleep(wait)
                waited += wait
                delay *= 2
                continue
            self._next = started + self._spacing(response.get("usage") or {})
            return response

    def _spacing(self, usage: dict[str, Any]) -> float:
        """Seconds from this request to the next, and the token counts recorded."""
        prompt = int(usage.get("prompt_tokens", 0))
        completion = int(usage.get("completion_tokens", 0))
        details = usage.get("completion_tokens_details") or {}
        self.tokens["prompt"] += prompt
        self.tokens["completion"] += completion
        self.tokens["reasoning"] += int(details.get("reasoning_tokens", 0) or 0)
        spacing = 60.0 / self.rpm
        if self.tpm:
            spacing = max(spacing, 60.0 * (prompt + completion) / (0.85 * self.tpm))
        return spacing

    def usage_line(self) -> str:
        """Calls, cache hits and tokens so far."""
        reasoning = self.tokens["reasoning"]
        return (
            f"{self.stats.calls} {self.provider} calls ({self.stats.retries} retries), "
            f"{self.cache_hits} cache hits; tokens: {self.tokens['prompt']} prompt, "
            f"{self.tokens['completion']} completion"
            + (f" (of which {reasoning} reasoning)" if reasoning else "")
        )


def items_from_report(report: dict[str, Any], key_facts: dict[str, list[str]]) -> list[JudgeItem]:
    """The accepted answers of an eval report (rows saved with their answer)."""
    llm = str(report["settings"].get("llm", "mock"))
    system = "mock" if llm.startswith("mock") else llm.split(":")[1]
    items = []
    for row in report["rows"]:
        answer = row.get("answer")
        if not answer:
            continue
        items.append(
            JudgeItem(
                id=f"{system}:{row['id']}",
                system=system,
                question=row["question"],
                language=answer["language"],
                key_facts=key_facts.get(row["id"], []),
                answer=answer,
                meta={
                    "golden_id": row["id"],
                    "golden_language": row["language"],
                    "type": row["type"],
                    "outcome": _outcome(row),
                },
            )
        )
    return items


def _outcome(row: dict[str, Any]) -> str:
    if row["type"] == "no_answer":
        return "answered_no_answer"
    return "correct" if any(a in row["expected"] for a in row["cited"]) else "wrong"
