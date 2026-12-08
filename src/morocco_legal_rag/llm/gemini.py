"""The Gemini adapter: the ``generateContent`` API behind the :class:`~.chat.JsonChat` interface.

Gemini-only knobs live here: the response schema in Gemini's form and the thinking budget
(``GEMINI_THINKING_BUDGET`` for answers, ``GEMINI_REWRITER_THINKING_BUDGET`` for rewrites).
The key is sent in the ``x-goog-api-key`` header, never in the URL.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from morocco_legal_rag.llm.chat import Reply
from morocco_legal_rag.llm.http import (
    CallStats,
    Post,
    ProviderUnavailableError,
    http_post,
    post_with_backoff,
)

log = logging.getLogger(__name__)

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
ENDPOINT = BASE_URL + "/models/{model}:generateContent"


def response_text(response: dict[str, Any]) -> str:
    """The answer text of a ``generateContent`` response (thought parts left out).

    Raises:
        ProviderUnavailableError: When the response has no candidate text (a blocked prompt).
    """
    candidates = response.get("candidates") or []
    if not candidates:
        reason = (response.get("promptFeedback") or {}).get("blockReason", "no candidate")
        raise ProviderUnavailableError(f"no answer ({reason})")
    first = candidates[0]
    parts = (first.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text:
        raise ProviderUnavailableError(f"empty answer ({first.get('finishReason', 'unknown')})")
    if first.get("finishReason") not in (None, "STOP"):
        # Truncated or filtered: returned as is, the checks reject what is unusable.
        log.warning("Gemini answer finished with %s", first.get("finishReason"))
    return text


class GeminiChat:
    """``generateContent`` with JSON output, temperature 0 and an optional thinking budget."""

    provider = "gemini"
    label = "Gemini"

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        base_url: str | None = None,
        timeout: float = 30.0,
        rate_limit_wait: float = 0.0,
        thinking_budget: int | None = None,
        post: Post | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Configure the model.

        Args:
            api_key: The Gemini API key (sent in a header only).
            model: The Gemini model id.
            base_url: The API root (default: Google's ``v1beta`` endpoint).
            timeout: Seconds per attempt.
            rate_limit_wait: Seconds to keep retrying in all after a rate limit (0: none).
            thinking_budget: Thinking tokens allowed (0: off where the model allows it; -1:
                the model decides; None: the request sets none, the model's default).
            post: The HTTP call (tests pass a fake).
            sleep: Waits between retries (tests pass a fake).
        """
        self._api_key = api_key
        self.model = model
        self.base_url = (base_url or BASE_URL).rstrip("/")
        self.timeout = timeout
        self.rate_limit_wait = rate_limit_wait
        self.thinking_budget = thinking_budget
        self._post = post or http_post
        self._sleep = sleep
        self.stats = CallStats()

    @property
    def name(self) -> str:
        """``gemini:model``."""
        return f"{self.provider}:{self.model}"

    @property
    def url(self) -> str:
        """The ``generateContent`` endpoint of the model."""
        return f"{self.base_url}/models/{self.model}:generateContent"

    def body(self, system: str, user: str, schema: dict[str, Any] | None) -> dict[str, Any]:
        """The ``generateContent`` request body."""
        config: dict[str, Any] = {"temperature": 0, "responseMimeType": "application/json"}
        if schema is not None:
            config["responseSchema"] = schema
        if self.thinking_budget is not None:
            config["thinkingConfig"] = {"thinkingBudget": self.thinking_budget}
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": config,
        }

    def complete(self, system: str, user: str, schema: dict[str, Any] | None) -> Reply:
        """The reply, or :class:`ProviderUnavailableError`."""
        response = post_with_backoff(
            self._post,
            self.url,
            {"Content-Type": "application/json", "x-goog-api-key": self._api_key},
            self.body(system, user, schema),
            timeout=self.timeout,
            rate_limit_wait=self.rate_limit_wait,
            sleep=self._sleep,
            stats=self.stats,
            label=self.label,
        )
        text = response_text(response)
        usage = response.get("usageMetadata") or {}
        return Reply(
            text=text,
            prompt_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0)),
            thinking_tokens=int(usage.get("thoughtsTokenCount", 0)),
            raw_usage=usage,
            served_model=str(response.get("modelVersion", "")),
        )

    def answer_key_parts(self) -> list[str]:
        """Model and thinking budget (the cache keys of answers made before the adapters)."""
        return [self.model, str(self.thinking_budget)]

    def rewrite_key_parts(self, prompt_version: str) -> list[str]:
        """Model, prompt version, and the thinking budget when one is set."""
        parts = [self.model, prompt_version]
        if self.thinking_budget is not None:
            parts.append(f"thinking={self.thinking_budget}")
        return parts
