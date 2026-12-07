"""The generation prompt and the answer format the model must return.

The model answers only from numbered excerpts and returns one JSON object::

    {"refuse": false,
     "paragraphs": [{"text": "...",
                     "citations": [{"chunk_id": "code-du-travail:ar:art-39:p01",
                                    "quote": "exact words copied from that excerpt"}]}]}

Citation enforcement (:mod:`morocco_legal_rag.generate.enforce`) checks it afterwards.
"""

from __future__ import annotations

from morocco_legal_rag.generate.llm import Excerpt, GenerationRequest
from morocco_legal_rag.schemas import Language

ANSWER_PROMPT_VERSION = "v2"
"""The answer prompt version, recorded with answers (earlier versions: docs/EVAL_LOG.md)."""

LANGUAGE_NAMES = {
    Language.FR: "French",
    Language.AR: "Modern Standard Arabic (simple, clear sentences)",
}

_V2 = """You answer questions about Moroccan law using ONLY the numbered excerpts \
provided. Rules:
1. Every paragraph of your answer cites at least one excerpt by its chunk_id, with a quote \
copied word for word from that excerpt's text (at least 3 words).
2. Never cite a chunk_id that is not in the excerpts. Never state a rule the excerpts do not \
contain.
3. The Arabic text is authoritative. An excerpt marked "French text may be outdated" must \
not be cited alone: also cite the Arabic excerpt of the same article. Base what you say on \
the Arabic text only; the outdated French quote may support a statement only where it says \
the same thing as the Arabic quote.
4. Answer in {language}.
5. Quote the rates, durations, amounts and inheritance shares (1/2, 1/4, النصف، الربع...) with \
their article; never compute a final amount (an indemnity, a number of days) or a \
distribution of an estate for the person's case or family.
6. If the excerpts do not answer the question, return {{"refuse": true, "paragraphs": []}}.
7. Write each paragraph in your own words (1 to 3 sentences), then support it with quotes. \
Every rule, condition, number, time limit and exception the paragraph states must appear in \
that paragraph's own quotes: if it is not quoted, do not say it. Quote a longer span when \
needed, and keep the conditions the quoted rule carries. A quote is one contiguous passage \
of one excerpt, copied character for character in that excerpt's language: \
never translated, never joined across excerpts with "...".
8. Answer only what is asked, in at most 4 paragraphs. Every paragraph must carry a citation: \
do not add general advice, introductions or conclusions without one.
9. If the excerpts answer only part of the question, answer that part only.
Return only this JSON object, nothing else:
{{"refuse": false, "paragraphs": [{{"text": "...", "citations": [{{"chunk_id": "...", \
"quote": "..."}}]}}]}}"""

SYSTEM_PROMPT = _V2
"""The answer prompt (version :data:`ANSWER_PROMPT_VERSION`)."""


def format_excerpt(excerpt: Excerpt) -> str:
    """One excerpt as shown to the model."""
    flag = " [French text may be outdated; the Arabic text is authoritative]"
    head = (
        f"[{excerpt.number}] chunk_id: {excerpt.chunk_id} | {excerpt.law_title}, "
        f"article {excerpt.article_number} | language: {excerpt.language.value}"
        f"{flag if excerpt.stale_french else ''}"
    )
    return f"{head}\n{excerpt.text}"


def build_request(
    question: str,
    excerpts: list[Excerpt],
    answer_language: Language,
) -> GenerationRequest:
    """The first-attempt request for a question."""
    user = "Excerpts:\n\n" + "\n\n".join(format_excerpt(e) for e in excerpts)
    user += f"\n\nQuestion: {question}"
    system = SYSTEM_PROMPT.format(language=LANGUAGE_NAMES[answer_language])
    return GenerationRequest(system, user, excerpts, answer_language)


def retry_request(previous: GenerationRequest, violations: list[str]) -> GenerationRequest:
    """The same request, with the reasons the previous answer was rejected."""
    feedback = "\n".join(f"- {v}" for v in violations)
    user = (
        f"{previous.user}\n\nYour previous answer was rejected:\n{feedback}\n"
        "Answer again, following every rule."
    )
    return GenerationRequest(
        previous.system,
        user,
        previous.excerpts,
        previous.answer_language,
        attempt=previous.attempt + 1,
        violations=violations,
    )
