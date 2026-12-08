"""Request and response bodies of the API, and their conversion from internal answers."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from morocco_legal_rag.generate.answer import Answer, answer_language, version_label
from morocco_legal_rag.retrieve.search import Retriever, SearchResult
from morocco_legal_rag.schemas import Language

Direction = Literal["rtl", "ltr"]


def direction(language: Language) -> Direction:
    """Text direction of a language."""
    return "rtl" if language is Language.AR else "ltr"


class AskRequest(BaseModel):
    """A question (French, Arabic or Darija)."""

    question: str = Field(min_length=1)


class SourceOut(BaseModel):
    """A cited (or listed) article."""

    number: int
    chunk_id: str
    law_id: str
    law_title: str
    article_number: str
    language: Language
    direction: Direction
    version_label: str = Field(description="In the answer language; never an internal marker.")
    quote: str | None = Field(description="The printed quote; None for a listed source.")
    stale_french: bool
    authoritative_for: str | None = Field(
        description="For the Arabic text of a cited French article: that French chunk."
    )
    see_also_for: str | None = Field(
        description="For a related article (e.g. a decree article): the cited chunk."
    )


class ParagraphOut(BaseModel):
    """A paragraph of the answer and the numbers of the sources it cites."""

    text: str
    sources: list[int]


class LawChoice(BaseModel):
    """A law that has the article number asked for."""

    law_id: str
    title_fr: str
    title_ar: str


class AskResponse(BaseModel):
    """An answer, or a refusal with its reason."""

    question: str
    cached: bool = False  # answered from the answer cache (timings are the first answer's)
    answer_language: Language
    direction: Direction
    refused: bool
    refusal_kind: str | None
    message: str | None
    paragraphs: list[ParagraphOut]
    sources: list[SourceOut]
    warnings: list[str]
    personal_note: str | None
    french_note: str | None = None
    understood_as: str | None = None
    extractive: bool = Field(
        default=False,
        description="Written by the extractive fallback (the answer model was unavailable, "
        "or none is configured): the paragraphs quote the texts without rephrasing.",
    )
    notice: str | None = Field(
        default=None, description="Shown above the answer when ``extractive`` is true."
    )
    disclaimer: str
    ambiguous_articles: dict[str, list[LawChoice]] = Field(
        description='For a "which law?" refusal: the laws that have each article number.'
    )
    timings_ms: dict[str, float]


def answer_out(
    answer: Answer, retriever: Retriever, laws: dict[str, dict[str, str]]
) -> AskResponse:
    """The API form of an internal answer."""
    language = answer.answer_language
    sources = []
    for s in answer.sources:
        chunk = retriever.chunks[s.chunk_id]
        sources.append(
            SourceOut(
                number=s.number,
                chunk_id=s.chunk_id,
                law_id=chunk.metadata.law_id,
                law_title=s.law_title,
                article_number=s.article_number,
                language=s.language,
                direction=direction(s.language),
                version_label=version_label(s.version_date, language),
                quote=s.printed_quote,
                stale_french=s.stale_french,
                authoritative_for=s.authoritative_for,
                see_also_for=s.see_also_for,
            )
        )
    retrieval = answer.retrieval
    ambiguous = retrieval.ambiguous_articles if retrieval else {}
    return AskResponse(
        question=answer.question,
        answer_language=language,
        direction=direction(language),
        refused=answer.refused,
        refusal_kind=answer.refusal_kind,
        message=answer.message,
        paragraphs=[ParagraphOut(text=p.text, sources=list(p.sources)) for p in answer.paragraphs],
        sources=sources,
        warnings=list(answer.warnings),
        personal_note=answer.personal_note,
        french_note=answer.french_note,
        understood_as=answer.understood_as,
        extractive=answer.fallback is not None,
        notice=answer.notice,
        disclaimer=answer.disclaimer,
        ambiguous_articles={
            number: [
                LawChoice(
                    law_id=law,
                    title_fr=laws.get(law, {}).get("fr", law),
                    title_ar=laws.get(law, {}).get("ar", law),
                )
                for law in law_ids
            ]
            for number, law_ids in ambiguous.items()
        },
        timings_ms={
            **(dict(retrieval.timings_ms) if retrieval else {}),
            **({"generation": answer.generation_ms} if answer.generation_ms is not None else {}),
        },
    )


def found_out(question: str, result: SearchResult) -> list[SourceOut]:
    """The articles retrieval found, before any is cited: one per law, article and language.

    Sent by the answer stream while the answer is written (no quote yet).
    """
    language = answer_language(question, result.darija.is_darija)
    found: list[SourceOut] = []
    seen: set[tuple[str, str, Language]] = set()
    for hit in result.hits:
        meta = hit.chunk.metadata
        key = (meta.law_id, meta.article_number, meta.language)
        if key in seen:
            continue
        seen.add(key)
        title = meta.law_title_ar if language is Language.AR else meta.law_title_fr
        found.append(
            SourceOut(
                number=len(found) + 1,
                chunk_id=hit.chunk.chunk_id,
                law_id=meta.law_id,
                law_title=title or meta.law_id,
                article_number=meta.article_number,
                language=meta.language,
                direction=direction(meta.language),
                version_label=version_label(meta.version_date, language),
                quote=None,
                stale_french=meta.language is Language.FR and meta.fr_version_mismatch,
                authoritative_for=None,
                see_also_for=None,
            )
        )
    return found


class ArticleText(BaseModel):
    """One language version of an article."""

    language: Language
    direction: Direction
    text: str
    hierarchy: list[str]
    version_label_fr: str
    version_label_ar: str


class ArticleOut(BaseModel):
    """An article in every indexed language, for "open the article"."""

    law_id: str
    article_number: str
    title_fr: str
    title_ar: str
    versions: list[ArticleText]
    related_ids: list[str]


class SearchRequest(BaseModel):
    """A retrieval query (debugging only)."""

    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


class SearchHit(BaseModel):
    """One retrieved chunk."""

    chunk_id: str
    law_id: str
    article_number: str
    language: Language
    score: float | None
    lookup: bool
    snippet: str


class QueueOut(BaseModel):
    """Whether a question is being answered, and how many wait."""

    busy: bool
    waiting: int
