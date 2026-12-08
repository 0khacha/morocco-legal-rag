"""LLM providers behind one interface, and the extractive MockLLM.

A provider receives a :class:`GenerationRequest` (system and user prompts, plus the same
excerpts in structured form) and returns raw text, expected to be the JSON object described
in :mod:`morocco_legal_rag.generate.prompt`. The configured LLM (:class:`~.remote.ChatLLM`,
any provider adapter) only reads the prompts; :class:`MockLLM` reads the structured
excerpts and answers
extractively: the fallback when the model is unavailable, and the provider of tests (offline,
deterministic). A provider that cannot answer at
all (quota, timeout, outage) raises :class:`LLMUnavailableError` instead of returning text,
so the failure is not mistaken for a bad answer.

MockLLM fault modes reproduce what citation enforcement must catch:

* ``invented_chunk``: cites a chunk ID that was not retrieved.
* ``paraphrase``: the "quote" is a paraphrase, not the printed text.
* ``missing_citation``: a paragraph without any citation.
* ``stale_french_only``: cites a stale French chunk without its Arabic counterpart.
* ``bad_json``: output that is not JSON.
* ``wrong_language``: answers in the other language.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol, TypedDict

from morocco_legal_rag.generate.quotes import through_list
from morocco_legal_rag.schemas import Language

if TYPE_CHECKING:
    from morocco_legal_rag.config import Settings

Fault = Literal[
    "invented_chunk",
    "paraphrase",
    "missing_citation",
    "stale_french_only",
    "bad_json",
    "wrong_language",
]
FAULTS: tuple[Fault, ...] = (
    "invented_chunk",
    "paraphrase",
    "missing_citation",
    "stale_french_only",
    "bad_json",
    "wrong_language",
)

_SENTENCE_END = re.compile(r"[.;؛:!?](?=\s|$)")
_MAX_QUOTE_WORDS = 40
MIN_QUOTE_WORDS = 3  # the citation check's minimum (enforce.py)


class CitationJSON(TypedDict):
    """A citation in the answer JSON."""

    chunk_id: str
    quote: str


class ParagraphJSON(TypedDict):
    """A paragraph in the answer JSON."""

    text: str
    citations: list[CitationJSON]


@dataclass(frozen=True)
class Excerpt:
    """One retrieved chunk as shown to the model."""

    number: int
    chunk_id: str
    language: Language
    article_number: str
    law_title: str
    text: str
    stale_french: bool = False
    law_of_fr: str | None = None  # "de la loi n° 09-08", for French prose


@dataclass(frozen=True)
class GenerationRequest:
    """Everything a provider needs for one attempt."""

    system: str
    user: str
    excerpts: list[Excerpt]
    answer_language: Language
    attempt: int = 1
    violations: list[str] = field(default_factory=list)


class LLMUnavailableError(Exception):
    """The provider could not produce any output (the reason is safe to log)."""


class LLMStopError(Exception):
    """The provider will not answer again soon (daily quota spent, model or key refused).

    Not caught by the Answerer: the command (or evaluation) stops, and a rerun resumes from
    what was saved and cached.
    """


class LLMProvider(Protocol):
    """Generates the raw answer text for a request."""

    @property
    def name(self) -> str:
        """Provider and model name."""
        ...

    def generate(self, request: GenerationRequest) -> str:
        """Raw model output (expected: the answer JSON)."""
        ...


def first_sentence(text: str) -> str:
    """The first sentence of at least 3 words, at most 40 words (an exact slice of ``text``).

    Shorter fragments, such as the list marker "1." that opens a numbered paragraph, are
    skipped: the citation check rejects quotes under 3 words. Falls back to the first
    fragment when no sentence is long enough. A sentence that ends with ":" (or "؛") and
    announces a list is quoted with the list items that follow (:func:`through_list`).
    """
    spans: list[tuple[int, int]] = []  # fragment offsets in text, stripped
    offset = 0
    for paragraph in text.split("\n"):
        start = 0
        for match in [*_SENTENCE_END.finditer(paragraph), None]:
            end = match.end() if match else len(paragraph)
            fragment = paragraph[start:end]
            if fragment.strip():
                lead = len(fragment) - len(fragment.lstrip())
                spans.append((offset + start + lead, offset + start + len(fragment.rstrip())))
            start = end
            if match is None:
                break
        offset += len(paragraph) + 1
    if not spans:
        return ""
    long_enough = [s for s in spans if len(text[s[0] : s[1]].split()) >= MIN_QUOTE_WORDS]
    start, end = (long_enough or spans)[0]
    listed, _ = through_list(text, end, start)
    if listed > end:  # a lead sentence comes with its list, whatever its length
        return text[start:listed]
    words = list(re.finditer(r"\S+", text[start:end]))
    if len(words) > _MAX_QUOTE_WORDS:
        return text[start : start + _clause_end(text[start:end], words)]
    return text[start:end]


def _clause_end(sentence: str, words: list[re.Match[str]]) -> int:
    """Where to cut a sentence over the word cap: after the last whole clause in the cap.

    The cut falls before the last comma or semicolon within the first
    :data:`_MAX_QUOTE_WORDS` words (at least :data:`MIN_QUOTE_WORDS` words in), so a quote
    does not stop after a preposition; with no such clause, at the word cap.
    """
    capped = words[:_MAX_QUOTE_WORDS]
    for index in range(len(capped) - 1, MIN_QUOTE_WORDS - 2, -1):
        if capped[index].group().endswith((",", ";", "،", "؛")):
            return capped[index].end() - 1
    return capped[-1].end()


class MockLLM:
    """Deterministic extractive answers from the structured excerpts.

    Args:
        fault: A fault to inject (see the module docstring), or None.
        fault_attempts: How many attempts are faulty (None: every attempt).
    """

    def __init__(self, fault: Fault | None = None, fault_attempts: int | None = None) -> None:
        """Configure the fault injection."""
        self.fault = fault
        self.fault_attempts = fault_attempts
        self.requests: list[GenerationRequest] = []

    @property
    def name(self) -> str:
        """Provider name, with the fault mode if any."""
        return f"mock(fault={self.fault})" if self.fault else "mock"

    def generate(self, request: GenerationRequest) -> str:
        """Quote the best excerpt in the answer language (and Arabic for stale French)."""
        self.requests.append(request)
        faulty = self.fault is not None and (
            self.fault_attempts is None or request.attempt <= self.fault_attempts
        )
        fault = self.fault if faulty else None
        if fault == "bad_json":
            return "Voici la réponse : l'article s'applique."
        if not request.excerpts:
            return json.dumps({"refuse": True, "paragraphs": []})

        language = request.answer_language
        if fault == "wrong_language":
            language = Language.FR if language is Language.AR else Language.AR
        primary = next((e for e in request.excerpts if e.language is language), None)
        primary = primary or request.excerpts[0]
        paragraphs = [self._paragraph(primary, language)]
        if primary.stale_french and fault != "stale_french_only":
            arabic = next(
                (
                    e
                    for e in request.excerpts
                    if e.language is Language.AR and e.article_number == primary.article_number
                ),
                None,
            )
            if arabic is not None:
                paragraphs.append(self._paragraph(arabic, language, authoritative=True))

        if fault == "invented_chunk":
            paragraphs[0]["citations"][0]["chunk_id"] = "code-du-travail:ar:art-9999:p01"
        elif fault == "paraphrase":
            quote = paragraphs[0]["citations"][0]["quote"]
            paragraphs[0]["citations"][0]["quote"] = " ".join(reversed(quote.split()))
        elif fault == "missing_citation":
            paragraphs[0]["citations"] = []
        return json.dumps({"refuse": False, "paragraphs": paragraphs}, ensure_ascii=False)

    @staticmethod
    def _paragraph(
        excerpt: Excerpt, language: Language, *, authoritative: bool = False
    ) -> ParagraphJSON:
        quote = first_sentence(excerpt.text)
        number, title = excerpt.article_number, excerpt.law_title
        if language is Language.AR:
            text = f"تنص المادة {number} من {title} على ما يلي: «{quote}»"
        elif authoritative:
            text = f"Le texte arabe de l'article {number}, qui fait foi, prévoit : « {quote} »"
        elif excerpt.language is Language.AR:
            # An Arabic-only text: its title is Arabic, so the French prose names the law by
            # its French short name, or not at all (the sources list the title).
            of = f" {excerpt.law_of_fr}" if excerpt.law_of_fr else ""
            text = f"Selon le texte arabe de l'article {number}{of} : « {quote} »"
        elif excerpt.law_of_fr:
            text = f"Selon l'article {number} {excerpt.law_of_fr} : « {quote} »"
        else:
            text = f"Selon l'article {number} ({title}) : « {quote} »"
        return {"text": text, "citations": [{"chunk_id": excerpt.chunk_id, "quote": quote}]}


def make_llm(
    settings: Settings, fault: Fault | None = None, *, transient_retry: bool = True
) -> LLMProvider:
    """The answer model ``LLM_*`` configures, or MockLLM without one.

    Args:
        settings: Runtime settings (provider, model, key, adapter knobs).
        fault: A MockLLM fault mode; always answered by MockLLM, whatever the provider.
        transient_retry: The model is retried once after a timeout or server error.
    """
    endpoint = settings.answer_endpoint
    if fault is not None or endpoint is None:
        return MockLLM(fault=fault)
    from morocco_legal_rag.generate.remote import ChatLLM, GenerationCache

    cache = GenerationCache(settings.generation_cache)
    if endpoint.provider == "gemini":
        from morocco_legal_rag.generate.gemini import GeminiLLM

        assert endpoint.api_key is not None  # checked by Settings
        return GeminiLLM(
            endpoint.api_key,
            model=endpoint.model,
            cache=cache,
            base_url=endpoint.base_url,
            timeout=endpoint.timeout,
            rate_limit_wait=settings.llm_rate_limit_wait,
            thinking_budget=settings.gemini_thinking_budget,
            transient_retry=transient_retry,
        )
    from morocco_legal_rag.llm.chat import OpenAICompatibleChat

    assert endpoint.base_url is not None  # checked by Settings
    chat = OpenAICompatibleChat(
        base_url=endpoint.base_url,
        model=endpoint.model,
        api_key=endpoint.api_key,
        timeout=endpoint.timeout,
        rate_limit_wait=settings.llm_rate_limit_wait,
        json_mode=settings.openai_compatible_json_mode,
        extra_body=endpoint.extra_body,
    )
    return ChatLLM(chat, cache=cache, transient_retry=transient_retry)


def serving_llms(settings: Settings) -> tuple[LLMProvider, MockLLM]:
    """The answer model and the extractive fallback, for the CLI, the API and the page.

    The fallback answers when the model is unavailable (quota, timeout, outage) and, with
    no model configured, every question; such answers carry a notice (see
    :class:`~.answer.Answerer`). The model does not retry a timeout or a server error here:
    the fallback answers at once.
    """
    fallback = MockLLM()
    if settings.active_llm == "mock":
        return fallback, fallback
    return make_llm(settings, transient_retry=False), fallback
