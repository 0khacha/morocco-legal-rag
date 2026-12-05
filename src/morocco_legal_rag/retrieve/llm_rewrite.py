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

import hashlib
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from morocco_legal_rag.lang.darija import DarijaAnalysis
from morocco_legal_rag.retrieve.rewrite import (
    CONDENSE_MIN_WORDS,
    MockRewriter,
    Rewrite,
    RewriteKind,
)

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

EXAMPLES: list[dict[str, str]] = [
    {
        "question": "باباهم هادي ربع شهور ما صيفط للدراري والو من بعد ما فارقنا، أشنو نقدر ندير؟",
        "msa_query": "توقف الأب بعد الطلاق عن الإنفاق على أولاده منذ أربعة أشهر، "
        "فما الذي يمكن القيام به؟",
        "fr_query": "Le père a cessé de payer la pension alimentaire de ses enfants depuis "
        "quatre mois, après le divorce : quels recours ?",
    },
    {
        "question": "lpatron rfed ysini liya contrat w ana khdam 3ndo 8 chhour",
        "msa_query": "رفض المشغل توقيع عقد الشغل مع أجير يعمل لديه منذ 8 أشهر، فما حقوقه؟",
        "fr_query": "L'employeur refuse de signer le contrat de travail d'un salarié qui "
        "travaille pour lui depuis 8 mois : quels sont ses droits ?",
    },
    {
        "question": "Mon patron m'a viré par téléphone après 12 ans, sans lettre ni "
        "indemnité, il a le droit ?",
        "msa_query": "هل يجوز للمشغل فصل أجير بعد 12 سنة من العمل عبر الهاتف "
        "دون رسالة فصل ولا تعويض؟",
        "fr_query": "L'employeur peut-il licencier par téléphone un salarié ayant 12 ans "
        "d'ancienneté, sans lettre de licenciement ni indemnité ?",
    },
]
"""Few-shot examples of v2. None is a golden-set question, but the first is close to g146."""

PROMPT_V2 = (
    "You rewrite questions about Moroccan law (labour code, family code, personal data law) "
    "so that they can be searched in the official legal texts. The question may be in "
    "French, Modern Standard Arabic, Moroccan Darija in Arabic script, or Arabizi (Darija "
    "in Latin letters with digits for Arabic sounds, e.g. 3 for ع, 7 for ح, 9 for ق).\n"
    "Rewrite it into a short legal question, once in Modern Standard Arabic (msa_query) "
    "and once in French (fr_query). Use the neutral wording of the legal texts (e.g. "
    "employer / المشغل, employee / الأجير, dismissal / الفصل) and the third person, but do "
    "not generalise: the rewrite describes the same situation as the question.\n"
    "Keep every fact: the people involved; what each of them did, failed to do or refused "
    "(stopped paying, refused to sign, dismissed the employee, did not declare them...); "
    "durations, dates, ages, amounts and other numbers, as given. Add nothing that the "
    "question does not say. Never answer the question and never name an article.\n"
    "language is the language of the question: fr, msa, darija or arabizi. confidence "
    "(0 to 1) is how sure you are that you understood the question.\n"
    "Examples (question, then msa_query and fr_query):\n"
    + "\n".join(json.dumps(example, ensure_ascii=False) for example in EXAMPLES)
)

PROMPTS: dict[str, str] = {"v1": PROMPT_V1, "v2": PROMPT_V2}
"""Rewrite prompts by version (``REWRITE_PROMPT``). A version is part of the cache key, so
change the text of a version only by adding a new one.

v1 (default): a short, neutral legal question. v2: keeps what each party did, failed to do
or refused, without generalising, with three examples. On the 30 Darija and Arabizi
questions v2 kept the same Recall@5 (25/26) but lowered MRR (0.87 to 0.79) and refused two
answerable questions: its literal wording ("a 14-year-old child") matches the law's
abstract terms ("the minimum age for employing minors") less well. See docs/RETRIEVAL.md.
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

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

Post = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]
"""``post(url, headers, body, timeout)`` -> the decoded JSON response."""


class RewriterUnavailableError(Exception):
    """The LLM gave no usable rewrite (the reason is safe to log: it holds no key)."""

    def __init__(self, reason: str, *, rate_limited: bool = False) -> None:
        """``rate_limited``: refused for now (HTTP 429 or 503), so a retry may succeed."""
        super().__init__(reason)
        self.rate_limited = rate_limited


FIRST_BACKOFF = 2.0
"""Seconds before the first retry after a rate limit; each next wait doubles."""


def http_post(
    url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    """POST JSON with the standard library; errors become :class:`RewriterUnavailableError`."""
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise RewriterUnavailableError("rate limit (HTTP 429)", rate_limited=True) from None
        if error.code == 503:
            raise RewriterUnavailableError("overloaded (HTTP 503)", rate_limited=True) from None
        raise RewriterUnavailableError(f"HTTP {error.code}") from None
    except TimeoutError:
        raise RewriterUnavailableError(f"timeout after {timeout:g} s") from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise RewriterUnavailableError(f"timeout after {timeout:g} s") from None
        raise RewriterUnavailableError(f"network error ({type(error.reason).__name__})") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise RewriterUnavailableError("response is not JSON") from None
    if not isinstance(data, dict):
        raise RewriterUnavailableError("response is not a JSON object")
    return data


class RewriteCache:
    """LLM rewrites on disk (JSON Lines ``{"key": ..., "rewrite": {...}}``), appended as made."""

    def __init__(self, path: Path | None) -> None:
        """Load ``path`` if it exists (None: an in-memory cache only)."""
        self.path = path
        self._entries: dict[str, dict[str, Any]] = {}
        if path is not None and path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self._entries[row["key"]] = row["rewrite"]

    @staticmethod
    def key(question: str, model: str, prompt: str = DEFAULT_PROMPT) -> str:
        """The cache key of a question rewritten by ``model`` with prompt version ``prompt``."""
        return hashlib.sha256("\x1f".join([question, model, prompt]).encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        """The cached rewrite, if any."""
        return self._entries.get(key)

    def put(self, key: str, rewrite: dict[str, Any]) -> None:
        """Keep a rewrite and append it to the file.

        A file that cannot be written (read-only volume, full disk) is logged and the rewrite
        kept in memory: the question must not fail for it.
        """
        self._entries[key] = rewrite
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                row = {"key": key, "rewrite": rewrite}
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError as error:
            log.warning("rewrite cache not written (%s): kept in memory", type(error).__name__)

    def __len__(self) -> int:
        """Rewrites held."""
        return len(self._entries)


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
        self.retries = 0
        self.with_lexicon = with_lexicon
        self.long_questions = long_questions
        self._post = post or http_post
        self.calls = 0
        self.fallbacks = 0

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
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._api_key}
        waited, delay = 0.0, FIRST_BACKOFF
        while True:
            self.calls += 1
            try:
                response = self._post(
                    ENDPOINT.format(model=self.model), headers, body, self.timeout
                )
                break
            except RewriterUnavailableError as error:
                pause = min(delay, self.rate_limit_wait - waited)
                if not error.rate_limited or pause <= 0:
                    raise
                self.retries += 1
                log.warning(
                    "Gemini %s: retry %d in %.0f s (%.0f of %.0f s waited)",
                    error,
                    self.retries,
                    pause,
                    waited,
                    self.rate_limit_wait,
                )
                self._sleep(pause)
                waited += pause
                delay *= 2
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
