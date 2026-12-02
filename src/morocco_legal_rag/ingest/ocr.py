"""OCR fallback with Tesseract, for PDF pages that have no text layer.

Tesseract is a system dependency (see the README): the ``tesseract`` binary plus the
``ara`` and ``fra`` language data. The binary is looked up in ``TESSERACT_CMD``, then on
``PATH``, then in the default Windows install folder.
"""

from __future__ import annotations

import io
import logging
import os
import shutil
from functools import cache
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image

from morocco_legal_rag.schemas import Language

log = logging.getLogger(__name__)

OCR_DPI = 300
TESSERACT_LANG: dict[Language, str] = {Language.AR: "ara", Language.FR: "fra"}
_WINDOWS_DEFAULT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


class OcrUnavailableError(RuntimeError):
    """Tesseract, or the language data a page needs, is not installed."""


def find_tesseract() -> Path | None:
    """Return the Tesseract binary to use, or None if none is installed."""
    configured = os.environ.get("TESSERACT_CMD")
    if configured:
        return Path(configured) if Path(configured).is_file() else None
    found = shutil.which("tesseract")
    if found:
        return Path(found)
    return _WINDOWS_DEFAULT if _WINDOWS_DEFAULT.is_file() else None


@cache
def available_languages() -> frozenset[str]:
    """Language data installed for Tesseract; empty if Tesseract is missing."""
    binary = find_tesseract()
    if binary is None:
        return frozenset()
    pytesseract.pytesseract.tesseract_cmd = str(binary)
    try:
        return frozenset(pytesseract.get_languages(config=""))
    except (pytesseract.TesseractNotFoundError, OSError):
        return frozenset()


def ocr_ready(language: Language) -> bool:
    """True if Tesseract and the language data for ``language`` are installed."""
    return TESSERACT_LANG[language] in available_languages()


def ocr_page(page: pymupdf.Page, language: Language) -> list[str]:
    """OCR one page and return its non-empty text lines.

    Args:
        page: The PDF page to render and recognise.
        language: Language of the page; selects the Tesseract model.

    Returns:
        The recognised lines, stripped, in reading order.

    Raises:
        OcrUnavailableError: If Tesseract or the needed language data is missing.
    """
    lang = TESSERACT_LANG[language]
    if not ocr_ready(language):
        msg = (
            f"page {page.number + 1} needs OCR but Tesseract with the {lang!r} language data "
            "is not installed (see README, 'System requirements')"
        )
        raise OcrUnavailableError(msg)
    pixmap = page.get_pixmap(dpi=OCR_DPI)
    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
    text: str = pytesseract.image_to_string(image, lang=lang)
    return [line.strip() for line in text.splitlines() if line.strip()]
