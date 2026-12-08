"""Query rewriting with the configured LLM provider, the lexicon rewriter as fallback.

Darija and Arabizi questions (and, behind ``REWRITE_LLM_LONG_FRENCH``, long French or
Arabic ones) are sent to the rewriter model (``REWRITER_*`` settings, defaulting to the
``LLM_*`` ones), which returns JSON::

    {"language": "fr|msa|darija|arabizi", "msa_query": "...", "fr_query": "...",
     "confidence": 0.0-1.0}

Retrieval then searches the original question, ``msa_query`` and ``fr_query`` (and, with
``QUERY_REWRITER=gemini+lexicon``, the lexicon rewrite too), and fuses them all; a rewrite
can add evidence but never hide what the original matched. Other questions keep the
lexicon rewriter's behaviour.

* **Cache**: every answer is kept in ``REWRITE_CACHE`` (JSON Lines), keyed by the question,
  the model (and what else the provider adapter says matters) and the prompt version
  (:data:`PROMPTS`), so an evaluation run twice makes no second call.
* **Fallback**: an API error, a timeout (``REWRITER_TIMEOUT``, 8 s), a rate limit or an
  unusable answer falls back to the lexicon rewrite, with a warning in the log.
* **The key** is sent in a header, never in the URL, and never logged.
* **Tests** never reach the network: they pass a fake ``post`` (and ``conftest`` blocks
  the real one).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from morocco_legal_rag.lang.darija import DarijaAnalysis
from morocco_legal_rag.llm.chat import JsonChat
from morocco_legal_rag.llm.gemini import GeminiChat
from morocco_legal_rag.llm.http import Post, ProviderUnavailableError, http_post
from morocco_legal_rag.retrieve.rewrite import (
    CONDENSE_MIN_WORDS,
    MockRewriter,
    Rewrite,
    RewriteKind,
)
from morocco_legal_rag.utils.jsonl_cache import JsonlCache, cache_key

log = logging.getLogger(__name__)

PROMPT_V1 = (
    "You rewrite questions about Moroccan law (labour code, family code, personal data law) "
    "so that they can be searched in the official legal texts. The question may be in "
    "French, Modern Standard Arabic, Moroccan Darija in Arabic script, or Arabizi (Darija "
    "in Latin letters with digits for Arabic sounds, e.g. 3 for ع, 7 for ح, 9 for ق).\n"
    "Rewrite it into a short, neutral legal question, once in Modern Standard Arabic "
    "(msa_query) and once in French (fr_query). Use the vocabulary of the legal texts "
    "(e.g. employer / المشغل, employee / الأجير, dismissal / الفصل).\n"
    "Keep every fact that matters: who is involved, durations, dates, amounts and other "
    "numbers, exactly as given. Add nothing that the question does not say. Never answer "
    "the question and never name an article.\n"
    "language is the language of the question: fr, msa, darija or arabizi. confidence "
    "(0 to 1) is how sure you are that you understood the question."
)

PROMPTS: dict[str, str] = {"v1": PROMPT_V1}
"""Rewrite prompts by version. A version is part of the cache key, so change the text of a
version only by adding a new one. A v2 (literal, with examples) lowered MRR and was removed;
see docs/EVAL_LOG.md and docs/RETRIEVAL.md.
"""
DEFAULT_PROMPT = "v1"

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "language": {"type": "STRING", "enum": ["fr", "msa", "darija", "arabizi"]},
        "msa_query": {"type": "STRING"},
        "fr_query": {"type": "STRING"},
        "confidence": {"type": "NUMBER"},
    },
    "required": ["language", "msa_query", "fr_query", "confidence"],
}

RewriterUnavailableError = ProviderUnavailableError
"""The LLM gave no usable rewrite (the name the rewriter's callers and tests use)."""

__all__ = ["http_post"]  # re-exported: tests reach the real HTTP call through this module


class RewriteCache(JsonlCache):
    """LLM rewrites on disk (JSON Lines ``{"key": ..., "rewrite": {...}}``), appended as made."""

    def __init__(self, path: Path | None) -> None:
        """Load ``path`` if it exists (None: an in-memory cache only)."""
        super().__init__(path, "rewrite")

    @staticmethod
    def key(
        question: str, model: str, prompt: str = DEFAULT_PROMPT, thinking: int | None = None
    ) -> str:
        """The cache key of a question rewritten by ``model`` with prompt version ``prompt``.

        A thinking budget other than the model's default (None) is part of the key.
        """
        if thinking is None:
            return cache_key(question, model, prompt)
        return cache_key(question, model, prompt, f"thinking={thinking}")


def parse_rewrite(response: dict[str, Any]) -> dict[str, Any]:
    """The rewrite JSON in a Gemini ``generateContent`` response, checked."""
    try:
        text = response["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise RewriterUnavailableError("no JSON rewrite in the response") from None
    return parse_rewrite_text(str(text))


def parse_rewrite_text(text: str) -> dict[str, Any]:
    """The rewrite JSON in a model's reply, checked against the schema."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise RewriterUnavailableError("no JSON rewrite in the response") from None
    if not isinstance(data, dict):
        raise RewriterUnavailableError("the rewrite is not a JSON object")
    msa, fr = data.get("msa_query"), data.get("fr_query")
    if not isinstance(msa, str) or not msa.strip():
        raise RewriterUnavailableError("the rewrite has no msa_query")
    if data.get("language") not in ("fr", "msa", "darija", "arabizi"):
        raise RewriterUnavailableError("the rewrite has no valid language")
    confidence = data.get("confidence")
    if not isinstance(confidence, int | float) or isinstance(confidence, bool):
        confidence = 0.0
    return {
        "language": data["language"],
        "msa_query": " ".join(msa.split()),
        "fr_query": " ".join(fr.split()) if isinstance(fr, str) else "",
        "confidence": max(0.0, min(1.0, float(confidence))),
    }


class LLMRewriter:
    """Darija and Arabizi rewritten by an LLM into MSA and French queries (lexicon fallback)."""

    def __init__(
        self,
        chat: JsonChat,
        *,
        fallback: MockRewriter,
        cache: RewriteCache,
        prompt: str = DEFAULT_PROMPT,
        with_lexicon: bool = False,
        long_questions: bool = False,
    ) -> None:
        """Configure the provider adapter, the fallback rewriter and the cache.

        Args:
            chat: The provider adapter (its timeout and rate-limit wait apply).
            fallback: The lexicon rewriter, used on any failure and for other questions.
            cache: Rewrites already made.
            prompt: The prompt version, a key of :data:`PROMPTS`.
            with_lexicon: Also search the lexicon rewrite (``llm+lexicon``).
            long_questions: Also rewrite French or Arabic questions of 15+ words.
        """
        if prompt not in PROMPTS:
            msg = f"unknown rewrite prompt {prompt!r} (known: {', '.join(PROMPTS)})"
            raise ValueError(msg)
        self.chat = chat
        self.fallback = fallback
        self.cache = cache
        self.prompt = prompt
        self.with_lexicon = with_lexicon
        self.long_questions = long_questions
        self.fallbacks = 0

    @property
    def model(self) -> str:
        """The rewriter model id."""
        return self.chat.model

    @property
    def calls(self) -> int:
        """HTTP calls made, retries included."""
        return self.chat.stats.calls

    @property
    def retries(self) -> int:
        """Retries after a rate limit."""
        return self.chat.stats.retries

    @property
    def name(self) -> str:
        """Provider, model and prompt version, ``+lexicon`` when both rewrites are searched."""
        return f"{self.chat.name}:{self.prompt}{'+lexicon' if self.with_lexicon else ''}"

    def wanted(self, query: str, darija: DarijaAnalysis) -> bool:
        """Whether ``query`` goes to the LLM (Darija, Arabizi, or a long question)."""
        if darija.is_darija:
            return True
        return self.long_questions and len(query.split()) >= CONDENSE_MIN_WORDS

    def llm_rewrite(self, query: str) -> dict[str, Any]:
        """The LLM's rewrite of ``query`` (cached), or :class:`RewriterUnavailableError`."""
        key = cache_key(query, *self.chat.rewrite_key_parts(self.prompt))
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        reply = self.chat.complete(PROMPTS[self.prompt], query, RESPONSE_SCHEMA)
        rewrite = parse_rewrite_text(reply.text)
        self.cache.put(key, rewrite)
        return rewrite

    def rewrite(self, query: str, darija: DarijaAnalysis) -> Rewrite | None:
        """The LLM rewrite for Darija and Arabizi, the lexicon rewrite otherwise or on failure."""
        lexicon = self.fallback.rewrite(query, darija)
        if not self.wanted(query, darija):
            return lexicon
        try:
            llm = self.llm_rewrite(query)
        except RewriterUnavailableError as error:
            self.fallbacks += 1
            log.warning(
                "%s rewrite unavailable (%s): lexicon rewrite used instead", self.chat.label, error
            )
            if lexicon is None:
                return None
            return Rewrite(
                lexicon.text, (*lexicon.kinds, "fallback"), lexicon.extra, lexicon.french
            )
        kinds: tuple[RewriteKind, ...] = ("llm",)
        extra = [llm["fr_query"]]
        if self.with_lexicon and lexicon is not None:
            kinds = (*kinds, *lexicon.kinds)
            extra.append(lexicon.text)
        return Rewrite(
            llm["msa_query"],
            kinds,
            extra=tuple(q for q in extra if q),
            french=llm["fr_query"] or None,
        )


class GeminiRewriter(LLMRewriter):
    """:class:`LLMRewriter` with the Gemini adapter, built from its own settings."""

    chat: GeminiChat

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        fallback: MockRewriter,
        cache: RewriteCache,
        base_url: str | None = None,
        timeout: float = 5.0,
        rate_limit_wait: float = 0.0,
        prompt: str = DEFAULT_PROMPT,
        thinking_budget: int | None = None,
        with_lexicon: bool = False,
        long_questions: bool = False,
        post: Post | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Configure the model, the fallback rewriter and the cache.

        Args:
            api_key: The Gemini API key (sent in a header only).
            model: The Gemini model id.
            fallback: The lexicon rewriter, used on any failure and for other questions.
            cache: Rewrites already made.
            base_url: The API root (default: Google's).
            timeout: Seconds before falling back.
            rate_limit_wait: Seconds to keep retrying in all after a rate limit, with
                exponential backoff, before falling back (0: fall back at once).
            prompt: The prompt version, a key of :data:`PROMPTS`.
            thinking_budget: Thinking tokens allowed (0: off; None: the model's default).
            with_lexicon: Also search the lexicon rewrite.
            long_questions: Also rewrite French or Arabic questions of 15+ words.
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
        super().__init__(
            chat,
            fallback=fallback,
            cache=cache,
            prompt=prompt,
            with_lexicon=with_lexicon,
            long_questions=long_questions,
        )

    @property
    def thinking_budget(self) -> int | None:
        """Thinking tokens allowed per rewrite."""
        return self.chat.thinking_budget

    @thinking_budget.setter
    def thinking_budget(self, value: int | None) -> None:
        self.chat.thinking_budget = value

    @property
    def timeout(self) -> float:
        """Seconds before falling back."""
        return self.chat.timeout
