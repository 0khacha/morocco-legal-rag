"""Glyph-level extraction. Arabic expectations compare code points (storage order)."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pymupdf
import pytest

from morocco_legal_rag.ingest import ocr
from morocco_legal_rag.ingest.pdf import (
    Glyph,
    drop_overprints,
    extract_pages,
    page_from_glyphs,
    row_text,
    visual_to_logical,
)
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit

BODY = 15.8
ADVANCE = 6.0  # width of one synthetic glyph
SPACE = 4.0


def rtl_line(text: str, baseline: float, size: float = BODY, right: float = 500.0) -> list[Glyph]:
    """Glyphs of a right-to-left line as Word lays them out, in logical stream order.

    Arabic letters advance leftwards; a run of digits/dots is laid out left to right
    inside its slot, as a bidi renderer does.
    """
    glyphs: list[Glyph] = []
    x = right
    for word in text.split(" "):
        if word and (word[0].isdigit()):
            left = x - ADVANCE * len(word)
            for i, ch in enumerate(word):
                glyphs.append(
                    Glyph(ch, left + i * ADVANCE, left + (i + 1) * ADVANCE, baseline, size)
                )
            x = left
        else:
            for ch in word:
                glyphs.append(Glyph(ch, x - ADVANCE, x, baseline, size))
                x -= ADVANCE
        x -= SPACE
    return glyphs


def ltr_line(text: str, baseline: float, size: float = BODY, left: float = 50.0) -> list[Glyph]:
    glyphs = []
    x = left
    for ch in text:
        width = SPACE if ch == " " else ADVANCE
        glyphs.append(Glyph(ch, x, x + width, baseline, size))
        x += width
    return glyphs


def codepoints(text: str) -> list[int]:
    return [ord(c) for c in text]


class TestVisualToLogical:
    def test_reverses_arabic_and_keeps_numbers(self) -> None:
        logical = "القانون رقم 19.12"
        visual = "19.12 " + "رقم"[::-1] + " " + "القانون"[::-1]
        assert codepoints(visual_to_logical(visual)) == codepoints(logical)

    def test_dates_in_brackets(self) -> None:
        logical = "القعدة 1437 (10 أغسطس 2016)"
        visual = ")2016 " + "أغسطس"[::-1] + " 10( 1437 " + "القعدة"[::-1]
        assert visual_to_logical(visual) == logical

    def test_latin_run_keeps_its_digits(self) -> None:
        logical = "انظر Article 5 أعلاه"
        visual = "أعلاه"[::-1] + " Article 5 " + "انظر"[::-1]
        assert visual_to_logical(visual) == logical

    def test_final_full_stop_ends_the_logical_string(self) -> None:
        visual = "." + "الشغل"[::-1]
        assert visual_to_logical(visual) == "الشغل."


class TestRowText:
    def test_arabic_line_is_logical(self) -> None:
        glyphs = rtl_line("تسري أحكام هذا القانون", baseline=100)
        text = row_text(glyphs, glyphs, Language.AR)
        assert text == "تسري أحكام هذا القانون"
        assert codepoints(text[:4]) == [0x062A, 0x0633, 0x0631, 0x064A]

    def test_law_number_stays_left_to_right(self) -> None:
        glyphs = rtl_line("القانون رقم 19.12", baseline=100)
        assert row_text(glyphs, glyphs, Language.AR).endswith("19.12")

    def test_lam_alef_ligature_is_repaired(self) -> None:
        # "أعلاه": the lam-alef ligature is a zero-width alef on the right edge of a lam.
        stream = [
            Glyph("أ", 54.0, 57.0, 100, BODY),
            Glyph("ع", 46.0, 54.0, 100, BODY),
            Glyph("ا", 45.9, 45.9, 100, BODY),
            Glyph("ل", 36.4, 45.9, 100, BODY),
            Glyph("ه", 32.0, 36.4, 100, BODY),
        ]
        assert codepoints(row_text(stream, stream, Language.AR)) == codepoints("أعلاه")

    @pytest.mark.parametrize(("hamza", "word"), [("أ", "الأولى"), ("إ", "الإلغاء")])
    def test_hamza_lam_alef_ligature_after_the_article_is_repaired(
        self, hamza: str, word: str
    ) -> None:
        # Regression check: a lam + hamza-alef ligature right after the article's alef must not
        # come out as "األ" / "اإل" (alef, hamza-alef, lam).
        tail = word[3:]  # the letters after the ligature
        stream = [
            Glyph("ا", 54.0, 57.0, 100, BODY),  # the article's alef
            Glyph(hamza, 53.9, 53.9, 100, BODY),  # zero-width alef of the ligature
            Glyph("ل", 46.0, 53.9, 100, BODY),
        ]
        x = 46.0
        for letter in tail:
            stream.append(Glyph(letter, x - 5.0, x, 100, BODY))
            x -= 5.0
        text = row_text(stream, stream, Language.AR)
        assert codepoints(text) == codepoints(word)
        assert not re.search("ا[أإآ]ل", text)

    def test_misplaced_arabic_spaces_are_ignored(self) -> None:
        glyphs = rtl_line("يحدد قانون", baseline=100)
        stray = Glyph(" ", glyphs[1].x0, glyphs[1].x0, 100, BODY)  # space inside "يحدد"
        stream = [glyphs[0], glyphs[1], stray, *glyphs[2:]]
        assert row_text(stream, stream, Language.AR) == "يحدد قانون"

    def test_french_line(self) -> None:
        glyphs = ltr_line("10. le refus", baseline=100)
        assert row_text(glyphs, glyphs, Language.FR) == "10. le refus"


class TestOverprints:
    def test_fake_bold_copy_is_dropped(self) -> None:
        first = rtl_line("الباب", baseline=100)
        copy = [Glyph(g.text, g.x0 + 0.76, g.x1 + 0.76, g.baseline + 0.76, g.size) for g in first]
        kept = drop_overprints(first + copy)
        assert kept == first

    def test_alef_beside_ligature_is_kept(self) -> None:
        # In "الاختبار" the ligature's zero-width alef sits where the article's alef starts.
        article_alef = Glyph("ا", 45.9, 49.0, 100, BODY)
        ligature_alef = Glyph("ا", 45.9, 45.9, 100, BODY)
        assert drop_overprints([article_alef, ligature_alef]) == [article_alef, ligature_alef]


class TestPageFromGlyphs:
    def _page(self) -> list[Glyph]:
        return [
            *rtl_line("المادة 4", baseline=100),
            *rtl_line("2", baseline=124, size=10.5, right=200),  # superscript marker
            *rtl_line("يحدد قانون خاص", baseline=128),
            *rtl_line("الذين تربطهم علاقة شغل.", baseline=152),
            *rtl_line("2 - تم إحلال تسمية", baseline=700, size=12.8),
            *rtl_line("بمقتضى القانون رقم 19.12 السالف", baseline=715, size=12.8),
            *ltr_line("- 10 -", baseline=790),
        ]

    def test_lines_are_top_to_bottom_without_page_number(self) -> None:
        page = page_from_glyphs(self._page(), 10, Language.AR, BODY)
        assert page.lines == ["المادة 4", "يحدد قانون خاص", "الذين تربطهم علاقة شغل."]

    def test_marker_is_recorded_on_its_line(self) -> None:
        page = page_from_glyphs(self._page(), 10, Language.AR, BODY)
        assert page.markers == [(), ("2",), ()]

    def test_footnote_is_separated_and_numbered(self) -> None:
        page = page_from_glyphs(self._page(), 10, Language.AR, BODY)
        assert len(page.footnotes) == 1
        note = page.footnotes[0]
        assert note.number == "2"
        assert note.text == "تم إحلال تسمية بمقتضى القانون رقم 19.12 السالف"

    def test_small_article_heading_stays_in_body(self) -> None:
        glyphs = [
            *rtl_line("يمكن للسلطة أن تسحب الرخصة.", baseline=100),
            *rtl_line("المادة 517", baseline=124, size=12.8),
            *rtl_line("يجب أن يكون عقد الشغل مطابقا.", baseline=148),
        ]
        page = page_from_glyphs(glyphs, 140, Language.AR, BODY)
        assert "المادة 517" in page.lines


def _blank_pdf(path: Path) -> Path:
    doc = pymupdf.Document()
    doc.new_page()
    doc.save(path)
    doc.close()
    return path


class TestOcrFallback:
    def test_page_without_text_layer_is_ocrd_flagged_and_logged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        monkeypatch.setattr(ocr, "ocr_page", lambda page, language: ["Article premier"])
        with caplog.at_level(logging.INFO, logger="morocco_legal_rag.ingest.pdf"):
            pages = extract_pages(_blank_pdf(tmp_path / "scan.pdf"), Language.FR)
        assert pages[0].ocr is True
        assert pages[0].lines == ["Article premier"]
        assert "OCR used on 1 page(s): [1]" in caplog.text

    def test_missing_tesseract_raises_a_clear_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(ocr, "ocr_ready", lambda language: False)
        with pytest.raises(ocr.OcrUnavailableError, match="'ara' language data"):
            extract_pages(_blank_pdf(tmp_path / "scan.pdf"), Language.AR)


class TestFractions:
    """Inheritance shares (Code de la famille, Livre VI): 1/4 must never become 4/1."""

    @pytest.mark.parametrize("fraction", ["1/2", "1/4", "1/8", "2/3", "1/3", "1/6", "9/27"])
    def test_a_fraction_in_an_arabic_line_keeps_its_order(self, fraction: str) -> None:
        glyphs = rtl_line(f"للزوجة {fraction} من التركة", baseline=100)
        text = row_text(glyphs, glyphs, Language.AR)
        assert fraction in text
        numerator, denominator = fraction.split("/")
        assert f"{denominator}/{numerator}" not in text or numerator == denominator

    def test_a_fraction_in_a_french_line(self) -> None:
        glyphs = ltr_line("l'époux reçoit 3/8 et la mère 2/8", baseline=100)
        assert row_text(glyphs, glyphs, Language.FR) == "l'époux reçoit 3/8 et la mère 2/8"
