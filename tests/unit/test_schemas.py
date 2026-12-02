from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from morocco_legal_rag.schemas import (
    TODO_VERIFY,
    ChunkMetadata,
    Language,
    LawStatus,
    Manifest,
    ManifestEntry,
)

pytestmark = pytest.mark.unit

# Synthetic values only: no real law numbers, dates or URLs are asserted here.
_SHA = "0" * 64


def _entry(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "law_id": "example-law",
        "title_fr": "Loi d'exemple",
        "law_number": TODO_VERIFY,
        "language": "fr",
        "file": "example-law/fr.pdf",
        "source_url": "https://www.example.gov.ma/doc.pdf",
        "downloaded_at": "2026-01-01",
        "publication_date": TODO_VERIFY,
        "bo_number": TODO_VERIFY,
        "status": "in_force",
        "consolidated": True,
        "sha256": _SHA,
    }
    base.update(overrides)
    return base


def _chunk(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "law_id": "example-law",
        "law_title_fr": "Loi d'exemple",
        "law_title_ar": None,
        "law_number": TODO_VERIFY,
        "article_number": "12 bis",
        "hierarchy_path_ar": ["الكتاب الأول", "القسم الثاني"],
        "hierarchy_path_fr": ["Livre I", "Titre II"],
        "language": "fr",
        "version_date": TODO_VERIFY,
        "bo_number": TODO_VERIFY,
        "status": "amended",
        "source_url": "https://www.example.gov.ma/doc.pdf",
        "page": 3,
    }
    base.update(overrides)
    return base


class TestManifestEntry:
    def test_valid_entry_with_todo_sentinels(self) -> None:
        entry = ManifestEntry.model_validate(_entry())
        assert entry.language is Language.FR
        assert entry.status is LawStatus.IN_FORCE
        assert entry.publication_date == TODO_VERIFY

    def test_source_url_may_be_unverified(self) -> None:
        assert (
            ManifestEntry.model_validate(_entry(source_url=TODO_VERIFY)).source_url == TODO_VERIFY
        )

    @pytest.mark.parametrize(
        "url",
        ["https://example.com/doc.pdf", "https://gov.ma.evil.com/x.pdf", "https://notgov.ma/x"],
    )
    def test_rejects_non_official_domains(self, url: str) -> None:
        with pytest.raises(ValidationError, match="official domain"):
            ManifestEntry.model_validate(_entry(source_url=url))

    @pytest.mark.parametrize("path", ["C:\\raw\\a.pdf", "/abs/a.pdf", "../outside.pdf", "a\\b.pdf"])
    def test_rejects_non_portable_paths(self, path: str) -> None:
        with pytest.raises(ValidationError, match="relative forward-slash path"):
            ManifestEntry.model_validate(_entry(file=path))

    def test_requires_at_least_one_title(self) -> None:
        with pytest.raises(ValidationError, match="title"):
            ManifestEntry.model_validate(_entry(title_fr=None, title_ar=None))

    def test_rejects_unknown_status(self) -> None:
        with pytest.raises(ValidationError):
            ManifestEntry.model_validate(_entry(status="abrogated"))

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError):
            ManifestEntry.model_validate(_entry(notes="free text"))

    def test_rejects_bad_checksum(self) -> None:
        with pytest.raises(ValidationError):
            ManifestEntry.model_validate(_entry(sha256="abc"))


class TestManifest:
    def test_ar_and_fr_versions_of_same_law_coexist(self) -> None:
        manifest = Manifest.model_validate(
            {"documents": [_entry(), _entry(language="ar", title_ar="قانون", file="x/ar.pdf")]}
        )
        assert {d.language for d in manifest.documents} == {Language.AR, Language.FR}

    def test_rejects_duplicate_law_language(self) -> None:
        with pytest.raises(ValidationError, match="duplicate"):
            Manifest.model_validate({"documents": [_entry(), _entry()]})


class TestChunkMetadata:
    def test_valid_chunk(self) -> None:
        chunk = ChunkMetadata.model_validate(_chunk())
        assert chunk.article_number == "12 bis"
        assert chunk.status is LawStatus.AMENDED

    def test_is_immutable(self) -> None:
        chunk = ChunkMetadata.model_validate(_chunk())
        with pytest.raises(ValidationError):
            chunk.page = 4  # type: ignore[misc]

    @pytest.mark.parametrize("page", [0, -1])
    def test_page_is_one_based(self, page: int) -> None:
        with pytest.raises(ValidationError):
            ChunkMetadata.model_validate(_chunk(page=page))

    def test_empty_article_number_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ChunkMetadata.model_validate(_chunk(article_number="  "))
