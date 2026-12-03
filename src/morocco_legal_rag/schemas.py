"""Core data models: source manifest entries and chunk metadata.

Rule: facts that have not been checked against an official source are written as the
literal sentinel :data:`TODO_VERIFY` and listed in ``docs/VERIFY.md``. Never guess.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Any, Literal, Self
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

TODO_VERIFY: Literal["TODO:verify"] = "TODO:verify"
"""Sentinel for a fact that still has to be checked against an official source."""

Unverified = Literal["TODO:verify"]

_LAW_ID = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"

OFFICIAL_DOMAIN_SUFFIXES: tuple[str, ...] = (".gov.ma",)
"""Hosts allowed as document sources. Adding a domain requires a documented decision."""


class LawStatus(StrEnum):
    """Legal status of a text at the version stored in the corpus."""

    IN_FORCE = "in_force"
    AMENDED = "amended"
    REPEALED = "repealed"


class Language(StrEnum):
    """Language of a stored text. Arabic is the authoritative official language."""

    AR = "ar"
    FR = "fr"


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class _OmitsEmptyRelated(BaseModel):
    """Leaves ``related_ids`` out of serialized output when it is empty.

    Laws without related texts (the Code du travail) keep byte-identical ``articles.jsonl``
    and ``chunks.jsonl``, so their index stays valid.
    """

    @model_serializer(mode="wrap")
    def _omit_empty_related(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if not data.get("related_ids"):
            data.pop("related_ids", None)
        return data


_RELATED_IDS: Any = Field(
    default_factory=list,
    description="Article IDs of related texts, e.g. the decree articles a law article points to.",
)


def _check_official_url(url: HttpUrl) -> HttpUrl:
    host = (urlparse(str(url)).hostname or "").lower()
    if not any(host == s.lstrip(".") or host.endswith(s) for s in OFFICIAL_DOMAIN_SUFFIXES):
        msg = f"source host {host!r} is not an allowed official domain {OFFICIAL_DOMAIN_SUFFIXES}"
        raise ValueError(msg)
    return url


class AmendingText(_Strict):
    """A law that amended the document, as listed by the document itself.

    Values are copied as printed in the source and stay listed in ``docs/VERIFY.md`` until
    checked against the Bulletin Officiel.
    """

    law_number: str = Field(min_length=1, description='As printed, e.g. "19.12".')
    dahir: str | Unverified = Field(description='Promulgating dahir, e.g. "1.16.121".')
    bo_number: str | Unverified
    bo_date: date | Unverified = Field(description="Publication date in the Bulletin Officiel.")


class ManifestEntry(_Strict):
    """One downloaded source file, as recorded in ``data/manifest.yaml``.

    The Arabic and French versions of the same law share ``law_id`` and differ by
    ``language``.
    """

    law_id: str = Field(pattern=_LAW_ID)
    title_fr: str | None = None
    title_ar: str | None = None
    law_number: str | Unverified
    language: Language
    file: str = Field(description="Path relative to data/raw/, forward slashes only.")
    source_url: HttpUrl | Unverified
    downloaded_at: date
    publication_date: date | Unverified
    bo_number: str | Unverified
    amending_texts: list[AmendingText] = Field(default_factory=list)
    status: LawStatus
    consolidated: bool
    version_date: date | Unverified | None = Field(
        default=None, description="Date a consolidated text is current to, as it states."
    )
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    text_type: Literal["law", "decree"] = Field(
        default="law", description="A law (or code), or a decree taken for its application."
    )
    implements: str | None = Field(
        default=None, pattern=_LAW_ID, description="For a decree: the law_id it applies."
    )

    @field_validator("file")
    @classmethod
    def _relative_posix_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if "\\" in value or path.is_absolute() or ".." in path.parts:
            msg = f"file must be a relative forward-slash path inside data/raw/, got {value!r}"
            raise ValueError(msg)
        return value

    @field_validator("source_url")
    @classmethod
    def _official_source(cls, value: HttpUrl | str) -> HttpUrl | str:
        return value if isinstance(value, str) else _check_official_url(value)

    @model_validator(mode="after")
    def _has_title(self) -> Self:
        if self.title_fr is None and self.title_ar is None:
            raise ValueError("at least one of title_fr / title_ar is required")
        if (self.implements is not None) != (self.text_type == "decree"):
            raise ValueError("a decree names the law it implements (implements), a law does not")
        return self


class Manifest(_Strict):
    """The full source manifest."""

    schema_version: Literal[1] = 1
    documents: list[ManifestEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_law_language(self) -> Self:
        seen: set[tuple[str, Language]] = set()
        for doc in self.documents:
            key = (doc.law_id, doc.language)
            if key in seen:
                msg = f"duplicate manifest entry for law_id={doc.law_id!r}, language={doc.language}"
                raise ValueError(msg)
            seen.add(key)
        return self


class ChunkMetadata(_OmitsEmptyRelated, _Strict):
    """Metadata attached to every indexed chunk (one article, or one alinéa of a long one)."""

    law_id: str
    law_title_fr: str | None
    law_title_ar: str | None
    law_number: str | Unverified
    article_number: str = Field(min_length=1, description='e.g. "184" or "184 bis".')
    hierarchy_path_ar: list[str] = Field(description="Arabic headings, outermost first.")
    hierarchy_path_fr: list[str] = Field(description="French headings, outermost first.")
    language: Language
    version_date: date | Unverified
    bo_number: str | Unverified
    status: LawStatus
    source_url: HttpUrl | Unverified
    page_start: int = Field(ge=1, description="PDF page where the chunk's text starts.")
    page_end: int = Field(ge=1, description="PDF page where the chunk's text ends.")
    ocr: bool = Field(default=False, description="True if any of the text came from OCR.")
    fr_version_mismatch: bool = Field(
        default=False, description="The French text may be stale: prefer the Arabic one."
    )
    related_ids: list[str] = _RELATED_IDS

    @field_validator("source_url")
    @classmethod
    def _official_source(cls, value: HttpUrl | str) -> HttpUrl | str:
        return value if isinstance(value, str) else _check_official_url(value)

    @model_validator(mode="after")
    def _page_order(self) -> Self:
        if self.page_end < self.page_start:
            raise ValueError("page_end must not be before page_start")
        return self


class ParsedArticle(_OmitsEmptyRelated, _Strict):
    """One article of one language version, as split from its PDF."""

    law_id: str = Field(pattern=_LAW_ID)
    language: Language
    article_number: str = Field(
        min_length=1, description='Canonical: "1", "184", "16-bis", "2-12" (see article_ref.py).'
    )
    hierarchy_path: list[str] = Field(description="Structural headings, outermost first.")
    text: str = Field(description="The article text as printed (extraction cleanup only).")
    search_text: str = Field(description="Folded copy of text, for matching only.")
    notes: list[str] = Field(
        default_factory=list, description="Footnotes whose marker appears in the article."
    )
    paragraph_pages: list[int] = Field(
        default_factory=list, description="Start page of each line (paragraph) of text."
    )
    related_ids: list[str] = _RELATED_IDS
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    ocr: bool = Field(default=False, description="True if any page of the article was OCR'd.")

    @model_validator(mode="after")
    def _page_order(self) -> Self:
        if self.page_end < self.page_start:
            raise ValueError("page_end must not be before page_start")
        if len(self.paragraph_pages) != len(self.text.splitlines()):
            raise ValueError("paragraph_pages needs one page per paragraph of text")
        return self


class Article(_OmitsEmptyRelated, _Strict):
    """One article with its Arabic and French versions side by side (``articles.jsonl``).

    Arabic is authoritative. ``fr_version_mismatch`` marks articles whose French text may
    not match the Arabic one, because the French source is an older consolidation; answers
    must then rely on the Arabic text and say that the French one may be outdated.
    """

    law_id: str = Field(pattern=_LAW_ID)
    article_number: str = Field(min_length=1)
    text_ar: str | None
    text_fr: str | None
    search_text_ar: str | None
    search_text_fr: str | None
    hierarchy_path_ar: list[str]
    hierarchy_path_fr: list[str]
    pages_ar: tuple[int, int] | None = Field(description="First and last PDF page, Arabic.")
    pages_fr: tuple[int, int] | None = Field(description="First and last PDF page, French.")
    paragraph_pages_ar: list[int] = Field(default_factory=list)
    paragraph_pages_fr: list[int] = Field(default_factory=list)
    notes_ar: list[str] = Field(default_factory=list)
    notes_fr: list[str] = Field(default_factory=list)
    related_ids: list[str] = _RELATED_IDS
    ocr_ar: bool = False
    ocr_fr: bool = False
    fr_version_mismatch: bool
    fr_mismatch_reasons: list[str] = Field(
        default_factory=list, description="Why the French text may differ from the Arabic."
    )

    @model_validator(mode="after")
    def _has_text(self) -> Self:
        if self.text_ar is None and self.text_fr is None:
            raise ValueError("an article needs at least one language version")
        if self.fr_version_mismatch != bool(self.fr_mismatch_reasons):
            raise ValueError("fr_version_mismatch must be true exactly when reasons are given")
        return self


class Chunk(_Strict):
    """One indexed unit (``chunks.jsonl``): an article, or a run of alinéas of a long one.

    ``text`` is the exact printed span of the article it covers. ``embed_text`` adds the
    context header (law, headings, article number, part) and any carried list lead-in; it
    is what gets embedded and BM25-indexed, never what gets quoted.
    """

    chunk_id: str = Field(pattern=r"^[a-z0-9-]+:(ar|fr):art-[0-9]+(-[a-z]+)?:p[0-9]{2}$")
    part: int = Field(ge=1)
    part_count: int = Field(ge=1)
    paragraph_start: int = Field(ge=0, description="First paragraph (line) index, inclusive.")
    paragraph_end: int = Field(ge=1, description="Last paragraph (line) index, exclusive.")
    text: str = Field(min_length=1)
    search_text: str
    embed_text: str
    lead_in: str | None = Field(
        default=None, description="List introduction repeated from an earlier part."
    )
    counterpart_ids: list[str] = Field(
        default_factory=list, description="Chunk IDs of the same article in the other language."
    )
    aligned_counterpart_id: str | None = Field(
        default=None, description="The other language's part with the same paragraphs."
    )
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    metadata: ChunkMetadata

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.part > self.part_count:
            raise ValueError("part must not exceed part_count")
        if self.paragraph_end <= self.paragraph_start:
            raise ValueError("paragraph_end must be after paragraph_start")
        return self
