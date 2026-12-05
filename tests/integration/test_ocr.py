"""OCR with the real Tesseract binary. Skipped when Tesseract or its language data is missing."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from morocco_legal_rag.ingest import ocr
from morocco_legal_rag.ingest.pdf import extract_pages
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.integration


def _scanned_pdf(path: Path, text: str) -> Path:
    """A one-page PDF holding only an image of ``text``: no text layer."""
    source = pymupdf.Document()
    page = source.new_page()
    page.insert_text((72, 120), text, fontsize=24)
    pixmap = page.get_pixmap(dpi=200)
    scan = pymupdf.Document()
    scan.new_page().insert_image(scan[0].rect, pixmap=pixmap)
    scan.save(path)
    return path


@pytest.mark.skipif(
    not ocr.ocr_ready(Language.FR),
    reason="Tesseract with the 'fra' language data is not installed (see docs/DATA.md)",
)
def test_french_scan_is_ocrd(tmp_path: Path) -> None:
    pages = extract_pages(_scanned_pdf(tmp_path / "scan.pdf", "Article premier"), Language.FR)
    assert pages[0].ocr is True
    assert "Article premier" in " ".join(pages[0].lines)


@pytest.mark.skipif(
    not ocr.ocr_ready(Language.AR),
    reason="Tesseract with the 'ara' language data is not installed (see docs/DATA.md)",
)
def test_arabic_language_data_is_usable() -> None:
    assert "ara" in ocr.available_languages()
