"""GeminiLLM: :class:`~.remote.ChatLLM` with the Gemini adapter, built from its own settings.

Kept as a class of its own so code and tests that build a Gemini answer model directly
(key, model, thinking budget, a fake ``post``) keep working; the generic path is
:func:`~.llm.make_llm` with ``LLM_PROVIDER=gemini``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from morocco_legal_rag.generate.llm import GenerationRequest
from morocco_legal_rag.generate.remote import (
    RESPONSE_SCHEMA,
    TRANSIENT_RETRY_WAIT,
    ChatLLM,
    GenerationCache,
    Usage,
)
from morocco_legal_rag.llm.gemini import GeminiChat, response_text
from morocco_legal_rag.llm.http import Post, http_post

__all__ = [
    "RESPONSE_SCHEMA",
    "TRANSIENT_RETRY_WAIT",
    "GeminiLLM",
    "GenerationCache",
    "Usage",
    "http_post",
    "response_text",
]


class GeminiLLM(ChatLLM):
    """Answers written by Gemini, cached; the same interface as MockLLM."""

    chat: GeminiChat

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        cache: GenerationCache,
        base_url: str | None = None,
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
            model: The Gemini model id.
            cache: Answers already generated.
            base_url: The API root (default: Google's).
            timeout: Seconds per attempt.
            rate_limit_wait: Seconds to keep retrying in all after a rate limit (0: none).
            thinking_budget: Thinking tokens allowed (0: off; -1: the model decides).
            transient_retry: Retry once after a timeout, network or server error. Off when
                serving: the extractive fallback answers at once instead.
            post: The HTTP call (tests pass a fake; default this module's ``http_post``).
            sleep: Waits between retries (tests pass a fake).
        """
        chat = GeminiChat(
            api_key,
            model=model,
            base_url=base_url,
            timeout=timeout,
            rate_limit_wait=rate_limit_wait,
            thinking_budget=thinking_budget,
            post=post or http_post,
            sleep=sleep,
        )
        super().__init__(chat, cache=cache, transient_retry=transient_retry, sleep=sleep)

    @property
    def thinking_budget(self) -> int | None:
        """Thinking tokens allowed per answer."""
        return self.chat.thinking_budget

    @thinking_budget.setter
    def thinking_budget(self, value: int | None) -> None:
        self.chat.thinking_budget = value

    @property
    def timeout(self) -> float:
        """Seconds per attempt."""
        return self.chat.timeout

    def body(self, request: GenerationRequest) -> dict[str, Any]:
        """The ``generateContent`` request body."""
        return self.chat.body(request.system, request.user, RESPONSE_SCHEMA)
