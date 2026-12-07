"""GeminiLLM: answers written by Gemini from the numbered excerpts, as the answer JSON.

The provider sends the request's system and user prompts as they are (see
:mod:`morocco_legal_rag.generate.prompt`), with temperature 0 and a response schema that
forces the answer JSON. It returns the raw text: citation enforcement, the retry and the
refusals in :mod:`morocco_legal_rag.generate.answer` are the same as for MockLLM.

Responses are cached by model, thinking budget and the full request text (a retry carries
the rejection reasons, so it has its own entry): an evaluation run twice gives the same
answers and makes no new call. When Gemini gives no response at all (quota, timeout,
outage, a blocked prompt), :class:`~.llm.LLMUnavailableError` is raised; nothing is cached.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from morocco_legal_rag.gemini_http import (
    CallStats,
    GeminiUnavailableError,
    Post,
    http_post,
    post_with_backoff,
)
from morocco_legal_rag.generate.llm import GenerationRequest, LLMStopError, LLMUnavailableError
from morocco_legal_rag.generate.prompt import ANSWER_PROMPT_VERSION
from morocco_legal_rag.utils.jsonl_cache import JsonlCache, cache_key

log = logging.getLogger(__name__)

TRANSIENT_RETRY_WAIT = 5.0
"""Seconds before the one retry after a timeout, a network error or a server error."""

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "refuse": {"type": "BOOLEAN"},
        "paragraphs": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "text": {"type": "STRING"},
                    "citations": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "chunk_id": {"type": "STRING"},
                                "quote": {"type": "STRING"},
                            },
                            "required": ["chunk_id", "quote"],
                            "propertyOrdering": ["chunk_id", "quote"],
                        },
                    },
                },
                "required": ["text", "citations"],
                "propertyOrdering": ["text", "citations"],
            },
        },
    },
    "required": ["refuse", "paragraphs"],
    "propertyOrdering": ["refuse", "paragraphs"],
}
"""The answer JSON of :mod:`~.prompt`, as a Gemini response schema."""


class GenerationCache(JsonlCache):
    """Generated answers on disk (``{"key": ..., "generation": {"text", "usage"}}``)."""

    def __init__(self, path: Path | None) -> None:
        """Load ``path`` if it exists (None: an in-memory cache only)."""
        super().__init__(path, "generation")


@dataclass
class Usage:
    """Tokens reported by Gemini, summed over the calls made (cache hits excluded)."""

    prompt: int = 0
    output: int = 0
    thoughts: int = 0

    def add(self, metadata: dict[str, Any]) -> None:
        """Add one response's ``usageMetadata``."""
        self.prompt += int(metadata.get("promptTokenCount", 0))
        self.output += int(metadata.get("candidatesTokenCount", 0))
        self.thoughts += int(metadata.get("thoughtsTokenCount", 0))


def response_text(response: dict[str, Any]) -> str:
    """The answer text of a ``generateContent`` response (thought parts left out).

    Raises:
        GeminiUnavailableError: When the response has no candidate text (a blocked prompt).
    """
    candidates = response.get("candidates") or []
    if not candidates:
        reason = (response.get("promptFeedback") or {}).get("blockReason", "no candidate")
        raise GeminiUnavailableError(f"no answer ({reason})")
    first = candidates[0]
    parts = (first.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text:
        raise GeminiUnavailableError(f"empty answer ({first.get('finishReason', 'unknown')})")
    if first.get("finishReason") not in (None, "STOP"):
        # Truncated or filtered: returned as is, citation enforcement rejects what is unusable.
        log.warning("Gemini answer finished with %s", first.get("finishReason"))
    return text


class GeminiLLM:
    """Answers written by Gemini, cached; the same interface as MockLLM."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        cache: GenerationCache,
        timeout: float = 30.0,
        rate_limit_wait: float = 0.0,
        thinking_budget: int = 1024,
        transient_retry: bool = True,
        post: Post | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Configure the model and the cache.

        Args:
            api_key: The Gemini API key (sent in a header only).
            model: The Gemini model, e.g. ``gemini-2.5-flash`` or ``gemini-2.5-flash-lite``.
            cache: Answers already generated.
            timeout: Seconds per attempt.
            rate_limit_wait: Seconds to keep retrying in all after a rate limit (0: none).
            thinking_budget: Thinking tokens allowed (0: off; -1: the model decides).
            transient_retry: Retry once after a timeout, network or server error. Off when
                serving: the extractive fallback answers at once instead.
            post: The HTTP call (tests pass a fake).
            sleep: Waits between retries (tests pass a fake).
        """
        self._api_key = api_key
        self.model = model
        self.cache = cache
        self.timeout = timeout
        self.rate_limit_wait = rate_limit_wait
        self.thinking_budget = thinking_budget
        self.transient_retry = transient_retry
        self._post = post or http_post
        self._sleep = sleep
        self.stats = CallStats()
        self.usage = Usage()
        self.cache_hits = 0
        self.failures = 0
        self.elapsed_ms = 0.0
        """Generation time so far, cached answers counted at the time of their original call."""
        self.untimed = 0
        """Cached answers saved before their call time was recorded."""

    @property
    def name(self) -> str:
        """Provider, model and prompt version."""
        return f"gemini:{self.model}:{ANSWER_PROMPT_VERSION}"

    def usage_line(self) -> str:
        """Calls, cache hits, failures and tokens so far, for reports (quota spent)."""
        return (
            f"{self.stats.calls} Gemini calls ({self.stats.retries} retries after a rate "
            f"limit, {self.failures} failed), {self.cache_hits} cache hits; tokens: "
            f"{self.usage.prompt} prompt, {self.usage.output} output, "
            f"{self.usage.thoughts} thinking"
        )

    def key(self, request: GenerationRequest) -> str:
        """The cache key of ``request`` for this model and thinking budget."""
        return cache_key(self.model, str(self.thinking_budget), request.system, request.user)

    def body(self, request: GenerationRequest) -> dict[str, Any]:
        """The ``generateContent`` request body."""
        return {
            "systemInstruction": {"parts": [{"text": request.system}]},
            "contents": [{"role": "user", "parts": [{"text": request.user}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": RESPONSE_SCHEMA,
                "thinkingConfig": {"thinkingBudget": self.thinking_budget},
            },
        }

    def _call(self, request: GenerationRequest) -> dict[str, Any]:
        """The response; a timeout, network or server error is retried once (if enabled)."""
        for attempt in (1, 2):
            try:
                return post_with_backoff(
                    self._post,
                    self.model,
                    self._api_key,
                    self.body(request),
                    timeout=self.timeout,
                    rate_limit_wait=self.rate_limit_wait,
                    sleep=self._sleep,
                    stats=self.stats,
                )
            except GeminiUnavailableError as error:
                transient = not (error.rate_limited or error.daily_limit or error.permanent)
                if attempt == 2 or not transient or not self.transient_retry:
                    raise
                log.warning("Gemini %s: retrying once in %.0f s", error, TRANSIENT_RETRY_WAIT)
                self._sleep(TRANSIENT_RETRY_WAIT)
        raise AssertionError("unreachable")  # pragma: no cover

    def generate(self, request: GenerationRequest) -> str:
        """The answer JSON text for ``request`` (cached), or :class:`LLMUnavailableError`."""
        key = self.key(request)
        cached = self.cache.get(key)
        if cached is not None:
            self.cache_hits += 1
            if "elapsed_ms" in cached:
                self.elapsed_ms += float(cached["elapsed_ms"])
            else:
                self.untimed += 1
            return str(cached["text"])
        start = time.perf_counter()
        try:
            response = self._call(request)
            text = response_text(response)
        except GeminiUnavailableError as error:
            self.failures += 1
            if error.daily_limit or error.permanent:
                raise LLMStopError(f"Gemini {self.model}: {error}") from error
            raise LLMUnavailableError(str(error)) from error
        elapsed = (time.perf_counter() - start) * 1000
        self.elapsed_ms += elapsed
        metadata = response.get("usageMetadata") or {}
        self.usage.add(metadata)
        self.cache.put(
            key,
            {"text": text, "usage": metadata, "model": self.model, "elapsed_ms": round(elapsed)},
        )
        return text
