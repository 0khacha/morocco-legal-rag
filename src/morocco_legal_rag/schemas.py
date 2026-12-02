"""Core data models: source manifest entries and chunk metadata.

Rule: facts that have not been checked against an official source are written as the
literal sentinel :data:`TODO_VERIFY` and listed in ``docs/VERIFY.md``. Never guess.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Literal, Self
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

TODO_VERIFY: Literal["TODO:verify"] = "TODO:verify"
"""Sentinel for a fact that still has to be checked against an official source."""

Unverified = Literal["TODO:verify"]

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


def _check_official_url(url: HttpUrl) -> HttpUrl:
    host = (urlparse(str(url)).hostname or "").lower()
    if not any(host == s.lstrip(".") or host.endswith(s) for s in OFFICIAL_DOMAIN_SUFFIXES):
        msg = f"source host {host!r} is not an allowed official domain {OFFICIAL_DOMAIN_SUFFIXES}"
        raise ValueError(msg)
    return url


class ManifestEntry(_Strict):
    """One downloaded source file, as recorded in ``data/manifest.yaml``.

    The Arabic and French versions of the same law share ``law_id`` and differ by
    ``language``.
    """

    law_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title_fr: str | None = None
    title_ar: str | None = None
    law_number: str | Unverified
    language: Language
    file: str = Field(description="Path relative to data/raw/, forward slashes only.")
    source_url: HttpUrl | Unverified
    downloaded_at: date
    publication_date: date | Unverified
    bo_number: str | Unverified
    amending_texts: list[str] = Field(default_factory=list)
    status: LawStatus
    consolidated: bool
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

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


class ChunkMetadata(_Strict):
    """Metadata attached to every indexed chunk (one article, or one alinéa of a long one)."""

    law_id: str
    law_title_fr: str | None
    law_title_ar: str | None
    law_number: str | Unverified
    article_number: str = Field(min_length=1, description='e.g. "184" or "184 bis".')
    hierarchy_path: list[str] = Field(description="e.g. ['Livre I', 'Titre II', 'Chapitre 3'].")
    language: Language
    version_date: date | Unverified
    bo_number: str | Unverified
    status: LawStatus
    source_url: HttpUrl | Unverified
    page: int = Field(ge=1)

    @field_validator("source_url")
    @classmethod
    def _official_source(cls, value: HttpUrl | str) -> HttpUrl | str:
        return value if isinstance(value, str) else _check_official_url(value)
