from __future__ import annotations

import pytest

from morocco_legal_rag.ingest.checks import isolated_arabic_letters

pytestmark = pytest.mark.unit


def test_a_letter_split_from_its_word_is_reported() -> None:
    # Decree 2-09-165, art. 34: the source PDF itself has a space in "التشفيرات".
    text = "أو خلال مقابلة شخصية.\n2. ا لتشفيرات والرموز والمختصرات"
    hits = isolated_arabic_letters(text)
    assert [(h.letter, h.context) for h in hits] == [("ا", "ابلة شخصية. 2. ا لتشفيرات والرم")]


@pytest.mark.parametrize(
    "text",
    [
        "يتعلق الأمر بالأجراء و المشغلين",  # the conjunction و
        "أ) بالإدلاء برأيها",  # list marker
        "ب - تلقي التصاريح",
        "طبقا للفقرة أ من المادة 8",  # a lettered paragraph in a reference
        "للفقرة 1 - أ و1 - ج من المادة 12",
        'تعرف اختصارا ب "اللجنة الوطنية"',  # preposition before a quotation
    ],
)
def test_legitimate_single_letters_are_not_reported(text: str) -> None:
    assert isolated_arabic_letters(text) == []
