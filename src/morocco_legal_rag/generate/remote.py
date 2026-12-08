"""ChatLLM: answers written by the configured LLM provider from the numbered excerpts.

The provider adapter (:mod:`morocco_legal_rag.llm.chat`) receives the request's system and
user prompts as they are (see :mod:`morocco_legal_rag.generate.prompt`) and the answer JSON
schema; it returns the raw text. Citation enforcement, the retry and the refusals in
:mod:`morocco_legal_rag.generate.answer` are the same as for MockLLM.

Responses are cached by what the adapter says they depend on (model, endpoint, provider
knobs such as a thinking budget) and the full request text (a retry carries the rejection
reasons, so it has its own entry): an evaluation run twice gives the same answers and makes
no new call. When the provider gives no response at all (quota, timeout, outage, a blocked
prompt), :class:`~.llm.LLMUnavailableError` is raised; nothing is cached.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from morocco_legal_rag.generate.llm import GenerationRequest, LLMStopError, LLMUnavailableError
from morocco_legal_rag.generate.prompt import ANSWER_PROMPT_VERSION
from morocco_legal_rag.llm.chat import JsonChat, Reply
from morocco_legal_rag.llm.http import CallStats, ProviderUnavailableError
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
"""The answer JSON of :mod:`~.prompt` (adapters convert it to their provider's form)."""


class GenerationCache(JsonlCache):
    """Generated answers on disk (``{"key": ..., "generation": {"text", "usage"}}``)."""

    def __init__(self, path: Path | None) -> None:
        """Load ``path`` if it exists (None: an in-memory cache only)."""
        super().__init__(path, "generation")


@dataclass
class Usage:
    """Tokens reported by the provider, summed over the calls made (cache hits excluded)."""

    prompt: int = 0
    output: int = 0
    thoughts: int = 0

    def add(self, reply: Reply) -> None:
        """Add one reply's token counts."""
        self.prompt += reply.prompt_tokens
        self.output += reply.output_tokens
        self.thoughts += reply.thinking_tokens


class ChatLLM:
    """Answers written by an LLM provider adapter, cached; the same interface as MockLLM."""

    def __init__(
        self,
        chat: JsonChat,
        *,
        cache: GenerationCache,
        transient_retry: bool = True,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Use ``chat`` and the cache.

        Args:
            chat: The provider adapter.
            cache: Answers already generated.
            transient_retry: Retry once after a timeout, network or server error. Off when
                serving: the extractive fallback answers at once instead.
            sleep: Waits between retries (tests pass a fake).
        """
        self.chat = chat
        self.cache = cache
        self.transient_retry = transient_retry
        self._sleep = sleep
        self.usage = Usage()
        self.cache_hits = 0
        self.failures = 0
        self.elapsed_ms = 0.0
        """Generation time so far, cached answers counted at the time of their original call."""
        self.untimed = 0
        """Cached answers saved before their call time was recorded."""

    @property
    def model(self) -> str:
        """The model id."""
        return self.chat.model

    @property
    def stats(self) -> CallStats:
        """HTTP calls and retries after a rate limit."""
        return self.chat.stats

    @property
    def name(self) -> str:
        """Provider, model and prompt version."""
        return f"{self.chat.name}:{ANSWER_PROMPT_VERSION}"

    def usage_line(self) -> str:
        """Calls, cache hits, failures and tokens so far, for reports (quota spent)."""
        return (
            f"{self.stats.calls} {self.chat.label} calls ({self.stats.retries} retries after a "
            f"rate limit, {self.failures} failed), {self.cache_hits} cache hits; tokens: "
            f"{self.usage.prompt} prompt, {self.usage.output} output, "
            f"{self.usage.thoughts} thinking"
        )

    def key(self, request: GenerationRequest) -> str:
        """The cache key of ``request`` for this provider, model and knobs."""
        return cache_key(*self.chat.answer_key_parts(), request.system, request.user)

    def _call(self, request: GenerationRequest) -> Reply:
        """The reply; a timeout, network or server error is retried once (if enabled)."""
        for attempt in (1, 2):
            try:
                return self.chat.complete(request.system, request.user, RESPONSE_SCHEMA)
            except ProviderUnavailableError as error:
                transient = not (error.rate_limited or error.daily_limit or error.permanent)
                if attempt == 2 or not transient or not self.transient_retry:
                    raise
                log.warning(
                    "%s %s: retrying once in %.0f s", self.chat.label, error, TRANSIENT_RETRY_WAIT
                )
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
            reply = self._call(request)
        except ProviderUnavailableError as error:
            self.failures += 1
            if error.daily_limit or error.permanent:
                raise LLMStopError(f"{self.chat.name}: {error}") from error
            raise LLMUnavailableError(str(error)) from error
        elapsed = (time.perf_counter() - start) * 1000
        self.elapsed_ms += elapsed
        self.usage.add(reply)
        self.cache.put(
            key,
            {
                "text": reply.text,
                "usage": reply.raw_usage,
                "model": self.chat.model,
                "elapsed_ms": round(elapsed),
            },
        )
        return reply.text
