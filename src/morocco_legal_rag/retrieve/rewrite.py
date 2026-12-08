"""Query rewriting before retrieval.

Darija becomes an MSA sentence, and a long situation a short legal question.

The retriever searches with both the original query and its rewrite and fuses the rankings
(RRF); the reranker scores each candidate against both and keeps the higher score, so a
rewrite can add evidence but never hide what the original query matched.

* :class:`MockRewriter` (default, key-free, deterministic): Darija terms are replaced from
  the reviewed lexicon entries, Arabizi (Darija in Latin letters) becomes an MSA query
  built from the reviewed Arabizi variants (:mod:`~morocco_legal_rag.lang.arabizi`), and a
  long question (``min_words`` or more) is condensed to its last interrogative sentence,
  cut after a ``:`` that introduces it.
* :class:`~morocco_legal_rag.retrieve.llm_rewrite.LLMRewriter` (``QUERY_REWRITER=llm``):
  Darija and Arabizi rewritten by the configured rewriter model into an MSA and a French
  query, cached on disk, with this lexicon rewriter as the fallback (``llm+lexicon``
  searches both).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.lang.darija import DarijaAnalysis, Lexicon, analyze
from morocco_legal_rag.lang.script import detect_script
from morocco_legal_rag.schemas import Language

if TYPE_CHECKING:
    from morocco_legal_rag.config import Settings

RewriteKind = Literal["darija", "arabizi", "condensed", "llm", "fallback"]

CONDENSE_MIN_WORDS = 15
_MIN_CONDENSED_WORDS = 4
# Content tokens the condensed question must keep (French stopwords are dropped; Arabic has
# no stopword list), so "Il a le droit ?" or "Que puis-je faire ?" are not used alone.
_MIN_CONTENT_TOKENS = {Language.FR: 4, Language.AR: 5}
_MAX_CONDENSED_SHARE = 0.75  # the condensed question keeps at most 75 % of the words
_SENTENCE = re.compile(r"[^.!?؟]+[.!?؟]*")
_QUESTION_MARK = re.compile(r"[?؟]")


@dataclass(frozen=True)
class Rewrite:
    """A rewritten query and what was done to it.

    ``text`` is the main rewrite (MSA for Darija), shown to the user as how the question
    was understood. ``extra`` holds more queries searched with it (an LLM's French rewrite,
    the lexicon rewrite); ``french`` is the French rewrite, shown with a French answer.
    """

    text: str
    kinds: tuple[RewriteKind, ...]
    extra: tuple[str, ...] = ()
    french: str | None = None

    @property
    def queries(self) -> list[str]:
        """Every rewritten query searched, main first, without duplicates."""
        return list(dict.fromkeys(q for q in (self.text, *self.extra) if q.strip()))

    @property
    def cache_text(self) -> str:
        """The rewritten queries as one string, for cache keys (one query: its text)."""
        return "".join(self.queries)


class QueryRewriter(Protocol):
    """Rewrites a query for retrieval (the original is always searched too)."""

    @property
    def name(self) -> str:
        """Rewriter name and options, recorded with evaluation runs."""
        ...

    def rewrite(self, query: str, darija: DarijaAnalysis) -> Rewrite | None:
        """The rewrite of ``query``, or None when it is kept as is."""
        ...


def condense_question(text: str, min_words: int = CONDENSE_MIN_WORDS) -> str | None:
    """The question in a long, situation-heavy query (an exact slice of ``text``), or None.

    Takes the last sentence with a question mark and, when a ``:`` introduces the question
    inside it, the part after the colon. Returns None for a short query, when there is no
    question mark, when the result is not clearly shorter, or when it keeps too few content
    words to stand on its own ("Il a le droit ?").
    """
    words = text.split()
    if len(words) < min_words:
        return None
    sentences = [s.strip() for s in _SENTENCE.findall(text) if s.strip()]
    questions = [s for s in sentences if _QUESTION_MARK.search(s)]
    if not questions:
        return None
    question = questions[-1]
    if ":" in question:
        after = question.rsplit(":", 1)[1].strip()
        if len(after.split()) >= _MIN_CONDENSED_WORDS:
            question = after
    count = len(question.split())
    if count < _MIN_CONDENSED_WORDS or count > _MAX_CONDENSED_SHARE * len(words):
        return None
    language = Language.FR if detect_script(question) == "fr" else Language.AR
    content = tokens_for(language, question, ar_prefixes=True, fr_analyzer=True)
    return question if len(content) >= _MIN_CONTENT_TOKENS[language] else None


class MockRewriter:
    """Lexicon-based Darija rewriting and rule-based condensing (no model)."""

    def __init__(self, *, condense: bool = True, min_words: int = CONDENSE_MIN_WORDS) -> None:
        """Choose whether long questions are condensed, and from how many words."""
        self.condense = condense
        self.min_words = min_words

    @property
    def name(self) -> str:
        """``mock``, or ``mock(no-condense)``."""
        return "mock" if self.condense else "mock(no-condense)"

    def rewrite(self, query: str, darija: DarijaAnalysis) -> Rewrite | None:
        """Darija terms to MSA (reviewed lexicon entries), then the condensed question."""
        text = query
        kinds: list[RewriteKind] = []
        if darija.rewritten:
            text = darija.rewritten
            kinds.append("arabizi" if darija.is_arabizi else "darija")
        if self.condense:
            short = condense_question(text, self.min_words)
            if short is not None:
                text = short
                kinds.append("condensed")
        return Rewrite(text, tuple(kinds)) if kinds else None


def make_rewriter(settings: Settings) -> QueryRewriter | None:
    """The rewriter ``QUERY_REWRITER`` names (None for ``off``; ``auto`` resolved)."""
    mode = settings.active_rewriter
    if mode == "off":
        return None
    lexicon = MockRewriter(condense=settings.rewrite_condense)
    endpoint = settings.rewriter_endpoint
    if not mode.startswith("llm") or endpoint is None:
        return lexicon
    from morocco_legal_rag.retrieve.llm_rewrite import GeminiRewriter, LLMRewriter, RewriteCache

    cache = RewriteCache(settings.rewrite_cache)
    with_lexicon = mode == "llm+lexicon"
    long_questions = settings.rewrite_llm_long_french
    if endpoint.provider == "gemini":
        assert endpoint.api_key is not None  # checked by Settings
        return GeminiRewriter(
            endpoint.api_key,
            model=endpoint.model,
            fallback=lexicon,
            cache=cache,
            base_url=endpoint.base_url,
            timeout=endpoint.timeout,
            rate_limit_wait=settings.llm_rate_limit_wait,
            thinking_budget=settings.gemini_rewriter_thinking_budget,
            with_lexicon=with_lexicon,
            long_questions=long_questions,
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
    return LLMRewriter(
        chat,
        fallback=lexicon,
        cache=cache,
        with_lexicon=with_lexicon,
        long_questions=long_questions,
    )


def rewrite_query(
    query: str, lexicon: Lexicon | None, rewriter: QueryRewriter | None
) -> tuple[DarijaAnalysis, Rewrite | None]:
    """The Darija analysis of ``query`` and its rewrite (None without a rewriter)."""
    darija = analyze(query, lexicon)
    return darija, rewriter.rewrite(query, darija) if rewriter else None
