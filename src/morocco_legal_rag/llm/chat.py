"""One interface for every LLM provider: a system prompt and a user prompt in, JSON text out.

Two adapters implement :class:`JsonChat`:

* :class:`OpenAICompatibleChat` (``openai_compatible``): ``POST {base_url}/chat/completions``,
  the API many providers and local servers share (hosted APIs, OpenRouter, Ollama, vLLM,
  LM Studio...). JSON output is asked for with ``response_format`` (``json_object`` by
  default, ``json_schema`` or none, see ``OPENAI_COMPATIBLE_JSON_MODE``).
* :class:`~.gemini.GeminiChat` (``gemini``): the Gemini ``generateContent`` API, with its
  response schema and thinking budget.

The answer generator (:mod:`morocco_legal_rag.generate.remote`), the query rewriter
(:mod:`morocco_legal_rag.retrieve.llm_rewrite`) and the judge use them through this interface
only. Failures raise :class:`~.http.ProviderUnavailableError`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from morocco_legal_rag.llm.http import (
    CallStats,
    Post,
    ProviderUnavailableError,
    http_post,
    post_with_backoff,
)

log = logging.getLogger(__name__)

JsonMode = Literal["json_object", "json_schema", "none"]


@dataclass
class Reply:
    """A model's text and what the provider reported about the call."""

    text: str
    prompt_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    raw_usage: dict[str, Any] = field(default_factory=dict)
    served_model: str = ""
    fingerprint: str = ""


class JsonChat(Protocol):
    """A provider adapter: one JSON reply per call."""

    provider: str
    model: str
    stats: CallStats

    @property
    def name(self) -> str:
        """``provider:model``, as reports show it."""
        ...

    @property
    def label(self) -> str:
        """How log lines and usage lines name the provider."""
        ...

    def complete(self, system: str, user: str, schema: dict[str, Any] | None) -> Reply:
        """The reply to ``system`` and ``user``, as JSON following ``schema`` if given."""
        ...

    def answer_key_parts(self) -> list[str]:
        """What, besides the prompts, an answer's cache key depends on."""
        ...

    def rewrite_key_parts(self, prompt_version: str) -> list[str]:
        """What, besides the question, a rewrite's cache key depends on."""
        ...


def to_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """A schema in Gemini's form (``"type": "OBJECT"``, ``propertyOrdering``) as JSON Schema."""
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "propertyOrdering":
            continue
        if key == "type" and isinstance(value, str):
            out[key] = value.lower()
        elif key == "properties" and isinstance(value, dict):
            out[key] = {name: to_json_schema(sub) for name, sub in value.items()}
        elif key == "items" and isinstance(value, dict):
            out[key] = to_json_schema(value)
        else:
            out[key] = value
    if out.get("type") == "object":
        out.setdefault("additionalProperties", False)
    return out


def _strip_fences(text: str) -> str:
    """The JSON inside a Markdown code fence, which some local models add anyway."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        if stripped.rstrip().endswith("```"):
            stripped = stripped.rstrip()[:-3]
    return stripped.strip()


class OpenAICompatibleChat:
    """``/chat/completions`` of any OpenAI-compatible API, with JSON output."""

    provider = "openai_compatible"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout: float = 30.0,
        rate_limit_wait: float = 0.0,
        json_mode: JsonMode = "json_object",
        extra_body: dict[str, Any] | None = None,
        post: Post | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Configure the endpoint and the model.

        Args:
            base_url: The API root, e.g. ``https://host/v1`` (``/chat/completions`` is added).
            model: The model id the provider expects.
            api_key: Sent as ``Authorization: Bearer``; None for servers that need none.
            timeout: Seconds per attempt.
            rate_limit_wait: Seconds to keep retrying in all after a rate limit (0: none).
            json_mode: ``json_object``, ``json_schema`` (the schema is sent) or ``none``.
            extra_body: Provider-specific request fields, merged into every request.
            post: The HTTP call (tests pass a fake).
            sleep: Waits between retries (tests pass a fake).
        """
        if not base_url:
            msg = "an OpenAI-compatible provider needs a base URL"
            raise ValueError(msg)
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._api_key = api_key
        self.timeout = timeout
        self.rate_limit_wait = rate_limit_wait
        self.json_mode = json_mode
        self.extra_body = dict(extra_body or {})
        self._post = post or http_post
        self._sleep = sleep
        self.stats = CallStats()

    @property
    def name(self) -> str:
        """``openai_compatible:model``."""
        return f"{self.provider}:{self.model}"

    @property
    def label(self) -> str:
        """The model id (the provider is whatever the base URL points to)."""
        return self.model

    @property
    def url(self) -> str:
        """The chat completions endpoint."""
        return f"{self.base_url}/chat/completions"

    def headers(self) -> dict[str, str]:
        """Content type, and the key when there is one."""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def body(self, system: str, user: str, schema: dict[str, Any] | None) -> dict[str, Any]:
        """The request body."""
        if schema is not None and self.json_mode != "json_schema":
            # Without a schema in the request, the model learns the fields from the prompt.
            system += (
                "\n\nReply with one JSON object only, following this JSON schema:\n"
                + json.dumps(to_json_schema(schema), ensure_ascii=False)
            )
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.json_mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        elif self.json_mode == "json_schema" and schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "schema": to_json_schema(schema)},
            }
        return {**body, **self.extra_body}

    def complete(self, system: str, user: str, schema: dict[str, Any] | None) -> Reply:
        """The reply, or :class:`ProviderUnavailableError`."""
        response = post_with_backoff(
            self._post,
            self.url,
            self.headers(),
            self.body(system, user, schema),
            timeout=self.timeout,
            rate_limit_wait=self.rate_limit_wait,
            sleep=self._sleep,
            stats=self.stats,
            label=self.label,
        )
        try:
            choice = response["choices"][0]
            content = choice["message"].get("content")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderUnavailableError("no message in the response") from None
        text = _strip_fences(str(content or ""))
        if not text:
            raise ProviderUnavailableError(
                f"empty answer ({choice.get('finish_reason', 'unknown')})"
            )
        if choice.get("finish_reason") not in (None, "stop"):
            # Truncated or filtered: returned as is, the checks reject what is unusable.
            log.warning("%s answer finished with %s", self.label, choice.get("finish_reason"))
        usage = response.get("usage") or {}
        details = usage.get("completion_tokens_details") or {}
        return Reply(
            text=text,
            prompt_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
            thinking_tokens=int(details.get("reasoning_tokens", 0) or 0),
            raw_usage=usage,
            served_model=str(response.get("model", "")),
            fingerprint=str(response.get("system_fingerprint") or ""),
        )

    def _identity(self) -> list[str]:
        extra = json.dumps(self.extra_body, sort_keys=True)
        return [self.provider, self.base_url, self.model, self.json_mode, extra]

    def answer_key_parts(self) -> list[str]:
        """Endpoint, model, JSON mode and extra fields."""
        return self._identity()

    def rewrite_key_parts(self, prompt_version: str) -> list[str]:
        """Endpoint, model, JSON mode, extra fields and the prompt version."""
        return [*self._identity(), prompt_version]
