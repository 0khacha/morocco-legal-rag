"""Query rewriting before retrieval.

Darija becomes an MSA sentence, and a long situation a short legal question.

The retriever searches with both the original query and its rewrite and fuses the rankings
(RRF); the reranker scores each candidate against both and keeps the higher score, so a
rewrite can add evidence but never hide what the original query matched.

* :class:`MockRewriter` (default, key-free, deterministic): Darija terms are replaced from
  the reviewed lexicon entries, and a long question (``min_words`` or more) is condensed to
  its last interrogative sentence, cut after a ``:`` that introduces it.
* :class:`GeminiRewriter`: a stub for phase 10 (an LLM rewrite); it makes no call yet.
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

RewriteKind = Literal["darija", "condensed"]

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
    """A rewritten query and what was done to it."""

    text: str
    kinds: tuple[RewriteKind, ...]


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
            kinds.append("darija")
        if self.condense:
            short = condense_question(text, self.min_words)
            if short is not None:
                text = short
                kinds.append("condensed")
        return Rewrite(text, tuple(kinds)) if kinds else None


class GeminiRewriter:
    """Phase 10: rewrite with Gemini (Darija to MSA, a situation to its legal question).

    A stub: it can be configured but makes no LLM call yet.
    """

    PROMPT = (
        "Rewrite the user's question for searching Moroccan law texts. If it is in Darija, "
        "translate it into one Modern Standard Arabic sentence. If it describes a situation, "
        "reduce it to the legal question it asks, keeping every fact that matters legally. "
        "Never answer the question. Return only the rewritten question."
    )

    @property
    def name(self) -> str:
        """``gemini(stub)`` until phase 10 picks the model."""
        return "gemini(stub)"

    def rewrite(self, query: str, darija: DarijaAnalysis) -> Rewrite | None:
        """Not available before phase 10."""
        msg = "GeminiRewriter is a phase 10 stub: query rewriting with an LLM is not wired yet"
        raise NotImplementedError(msg)


def make_rewriter(settings: Settings) -> QueryRewriter | None:
    """The rewriter ``QUERY_REWRITER`` names (None for ``off``)."""
    if settings.query_rewriter == "off":
        return None
    if settings.query_rewriter == "gemini":
        return GeminiRewriter()
    return MockRewriter(condense=settings.rewrite_condense)


def rewrite_query(
    query: str, lexicon: Lexicon | None, rewriter: QueryRewriter | None
) -> tuple[DarijaAnalysis, Rewrite | None]:
    """The Darija analysis of ``query`` and its rewrite (None without a rewriter)."""
    darija = analyze(query, lexicon)
    return darija, rewriter.rewrite(query, darija) if rewriter else None
