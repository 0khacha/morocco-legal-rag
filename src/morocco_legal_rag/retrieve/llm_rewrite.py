"""Query rewriting with an LLM (Gemini), the lexicon rewriter as fallback.

Darija and Arabizi questions (and, behind ``REWRITE_LLM_LONG_FRENCH``, long French or
Arabic ones) are sent to Gemini, which returns JSON::

    {"language": "fr|msa|darija|arabizi", "msa_query": "...", "fr_query": "...",
     "confidence": 0.0-1.0}

Retrieval then searches the original question, ``msa_query`` and ``fr_query`` (and, with
``QUERY_REWRITER=gemini+lexicon``, the lexicon rewrite too), and fuses them all; a rewrite
can add evidence but never hide what the original matched. Other questions keep the
lexicon rewriter's behaviour.

* **Cache**: every answer is kept in ``REWRITE_CACHE`` (JSON Lines), keyed by the question,
  the model and the prompt version (:data:`PROMPTS`), so an evaluation run twice makes no
  second call.
* **Fallback**: an API error, a timeout (``GEMINI_TIMEOUT``, 8 s), a rate limit or an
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

from morocco_legal_rag.gemini_http import (
    CallStats,
    GeminiUnavailableError,
    Post,
    http_post,
    post_with_backoff,
)
from morocco_legal_rag.lang.darija import DarijaAnalysis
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

RewriterUnavailableError = GeminiUnavailableError
"""The LLM gave no usable rewrite (the name the rewriter's callers and tests use)."""


class RewriteCache(JsonlCache):
    """LLM rewrites on disk (JSON Lines ``{"key": ..., "rewrite": {...}}``), appended as made."""

    def __init__(self, path: Path | None) -> None:
        """Load ``path`` if it exists (None: an in-memory cache only)."""
        super().__init__(path, "rewrite")

    @staticmethod
    def key(question: str, model: str, prompt: str = DEFAULT_PROMPT) -> str:
        """The cache key of a question rewritten by ``model`` with prompt version ``prompt``."""
        return cache_key(question, model, prompt)


def parse_rewrite(response: dict[str, Any]) -> dict[str, Any]:
    """The rewrite JSON in a ``generateContent`` response, checked against the schema."""
    try:
        text = response["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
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


class GeminiRewriter:
    """Darija and Arabizi rewritten by Gemini into MSA and French queries (lexicon fallback)."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        fallback: MockRewriter,
        cache: RewriteCache,
        timeout: float = 5.0,
        rate_limit_wait: float = 0.0,
        prompt: str = DEFAULT_PROMPT,
        with_lexicon: bool = False,
        long_questions: bool = False,
        post: Post | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Configure the model, the fallback rewriter and the cache.

        Args:
            api_key: The Gemini API key (sent in a header only).
            model: The Gemini model, e.g. ``gemini-2.5-flash``.
            fallback: The lexicon rewriter, used on any failure and for other questions.
            cache: Rewrites already made.
            timeout: Seconds before falling back.
            rate_limit_wait: Seconds to keep retrying in all after a rate limit, with
                exponential backoff, before falling back (0: fall back at once).
            prompt: The prompt version, a key of :data:`PROMPTS`.
            with_lexicon: Also search the lexicon rewrite (``gemini+lexicon``).
            long_questions: Also rewrite French or Arabic questions of 15+ words.
            post: The HTTP call (tests pass a fake).
            sleep: Waits between retries (tests pass a fake).
        """
        self._api_key = api_key
        self.model = model
        self.fallback = fallback
        self.cache = cache
        self.timeout = timeout
        self.rate_limit_wait = rate_limit_wait
        if prompt not in PROMPTS:
            msg = f"unknown rewrite prompt {prompt!r} (known: {', '.join(PROMPTS)})"
            raise ValueError(msg)
        self.prompt = prompt
        self._sleep = sleep
        self._stats = CallStats()
        self.with_lexicon = with_lexicon
        self.long_questions = long_questions
        self._post = post or http_post
        self.fallbacks = 0

    @property
    def calls(self) -> int:
        """HTTP calls made, retries included."""
        return self._stats.calls

    @property
    def retries(self) -> int:
        """Retries after a rate limit."""
        return self._stats.retries

    @property
    def name(self) -> str:
        """Model and prompt version, ``+lexicon`` when both rewrites are searched."""
        return f"gemini:{self.model}:{self.prompt}{'+lexicon' if self.with_lexicon else ''}"

    def wanted(self, query: str, darija: DarijaAnalysis) -> bool:
        """Whether ``query`` goes to the LLM (Darija, Arabizi, or a long question)."""
        if darija.is_darija:
            return True
        return self.long_questions and len(query.split()) >= CONDENSE_MIN_WORDS

    def llm_rewrite(self, query: str) -> dict[str, Any]:
        """The LLM's rewrite of ``query`` (cached), or :class:`RewriterUnavailableError`."""
        key = RewriteCache.key(query, self.model, self.prompt)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        body = {
            "systemInstruction": {"parts": [{"text": PROMPTS[self.prompt]}]},
            "contents": [{"role": "user", "parts": [{"text": query}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
                "responseSchema": RESPONSE_SCHEMA,
            },
        }
        response = post_with_backoff(
            self._post,
            self.model,
            self._api_key,
            body,
            timeout=self.timeout,
            rate_limit_wait=self.rate_limit_wait,
            sleep=self._sleep,
            stats=self._stats,
        )
        rewrite = parse_rewrite(response)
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
            log.warning("Gemini rewrite unavailable (%s): lexicon rewrite used instead", error)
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
