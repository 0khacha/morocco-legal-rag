from __future__ import annotations

import pytest

from morocco_legal_rag.ingest.normalize import clean_text, search_text
from morocco_legal_rag.schemas import Language

pytestmark = pytest.mark.unit


class TestCleanText:
    def test_keeps_arabic_letters_diacritics_and_tatweel(self) -> None:
        text = "بـمـوجـبـه الأجْر أعلاه ٢٠٢١"
        assert clean_text(text, Language.AR) == text

    def test_folds_presentation_forms(self) -> None:
        # U+FEFB is the isolated lam-alef ligature; NFKC gives lam (U+0644) + alef (U+0627).
        assert [ord(c) for c in clean_text("ﻻ", Language.AR)] == [0x0644, 0x0627]

    def test_removes_directional_marks_and_collapses_spaces(self) -> None:
        assert clean_text("\u200fالمادة\u00a0\u00a0  4 ", Language.AR) == "المادة 4"

    def test_symbol_font_bullet_becomes_dash(self) -> None:
        assert clean_text("\uf02d القانون رقم 19.12", Language.AR) == "- القانون رقم 19.12"

    def test_french_line_end_hyphen_is_kept_and_joined(self) -> None:
        assert clean_text("dommages-\nintérêts", Language.FR) == "dommages-intérêts"

    def test_keeps_at_most_one_blank_line(self) -> None:
        assert clean_text("a\n\n\n\nb", Language.FR) == "a\n\nb"


class TestSearchText:
    @pytest.mark.parametrize(
        ("raw", "folded"),
        [
            ("بـمـوجـبـه", "بموجبه"),  # tatweel
            ("أعلاه إلى آخر ٱلقانون", "اعلاه الي اخر القانون"),  # alef variants, ى
            ("المادة", "الماده"),  # ة → ه
            ("الأَجْرُ", "الاجر"),  # diacritics
            ("٢٠٢١ ۱۹", "2021 19"),  # Eastern Arabic and Persian digits
        ],
    )
    def test_arabic_folding(self, raw: str, folded: str) -> None:
        assert search_text(raw, Language.AR) == folded

    def test_french_is_casefolded(self) -> None:
        assert search_text("Le Salarié", Language.FR) == "le salarié"

    def test_original_text_is_not_modified(self) -> None:
        text = "أعلاه"
        search_text(text, Language.AR)
        assert text == "أعلاه"
