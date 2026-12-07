"""The numbers a text states, as values: digits and French or Arabic number words.

Used by citation enforcement: every number in a paragraph must be stated by its quotes
(``2288``, ``44``, "quarante-quatre", "أربع وأربعين" and "ستة وعشرون" are values, so a
paragraph may write in words what its quote writes in digits, or the other way round).

Deliberately small and conservative. Words that are often not numbers are left out: the
French "un/une" (articles) and "neuf" (also "new"), the Arabic "واحد" and "أحد" outside a
compound ("مرة واحدة" is "once"; "أحد" is also "anyone"), "أول" (first), and Arabic duals
("يومان"). A missed number lets a paragraph through, which
the judge still checks; a number read where there is none would reject a good answer.
"""

from __future__ import annotations

import re

_ARABIC_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# A digit group, with thousands groups ("2 288", "2.288" is not used in these texts) and a
# decimal part ("1,5", "1.5"). Law numbers ("65.99", "70.03") are skipped by the caller.
_DIGITS = re.compile(r"\d+(?:[  ]\d{3})*(?:[.,]\d+)?")

_FR_WORDS = {
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "sept": 7,
    "huit": 8,
    "dix": 10,
    "onze": 11,
    "douze": 12,
    "treize": 13,
    "quatorze": 14,
    "quinze": 15,
    "seize": 16,
    "vingt": 20,
    "vingts": 20,
    "trente": 30,
    "quarante": 40,
    "cinquante": 50,
    "soixante": 60,
    "cent": 100,
    "cents": 100,
    "mille": 1000,
}
_FR_ONE = {"un", "une"}  # numbers only inside a compound ("vingt et un", "trente-et-une")
_FR_NINE = "neuf"  # a number only inside a compound ("dix-neuf", "quatre-vingt-neuf")

# Normalised spelling (see _ar_norm): hamza forms -> ا, ة -> ه, ى -> ي, no diacritics.
_AR_UNITS = {
    "اثنان": 2,
    "اثنين": 2,
    "اثني": 2,
    "اثنتان": 2,
    "اثنتين": 2,
    "اثنتي": 2,
    "ثلاث": 3,
    "ثلاثه": 3,
    "اربع": 4,
    "اربعه": 4,
    "خمس": 5,
    "خمسه": 5,
    "ست": 6,
    "سته": 6,
    "سبع": 7,
    "سبعه": 7,
    "ثمان": 8,
    "ثماني": 8,
    "ثمانيه": 8,
    "تسع": 9,
    "تسعه": 9,
    # Ordinals 2-10 (ages and ranks: "الثامنة عشرة", eighteen years).
    "ثاني": 2,
    "ثانيه": 2,
    "ثالث": 3,
    "ثالثه": 3,
    "رابع": 4,
    "رابعه": 4,
    "خامس": 5,
    "خامسه": 5,
    "سادس": 6,
    "سادسه": 6,
    "سابع": 7,
    "سابعه": 7,
    "ثامن": 8,
    "ثامنه": 8,
    "تاسع": 9,
    "تاسعه": 9,
}
# 1 only in a compound: "أحد عشر" (11), "واحد وعشرون" (21). Alone, "واحدة" is "once" ("مرة
# واحدة", where a quote may say "مرة") or "a single", and "أحد" is "anyone".
_AR_ONE = {"واحد", "واحده", "احد", "احدي", "حادي", "حاديه"}
_AR_TEN = {"عشر", "عشره", "عاشر", "عاشره"}
_AR_TENS = {
    "عشرون": 20,
    "عشرين": 20,
    "ثلاثون": 30,
    "ثلاثين": 30,
    "اربعون": 40,
    "اربعين": 40,
    "خمسون": 50,
    "خمسين": 50,
    "ستون": 60,
    "ستين": 60,
    "سبعون": 70,
    "سبعين": 70,
    "ثمانون": 80,
    "ثمانين": 80,
    "تسعون": 90,
    "تسعين": 90,
}
_AR_HUNDREDS = {"مائه": 100, "مئه": 100, "مائتان": 200, "مائتين": 200, "مئتان": 200, "مئتين": 200}
_AR_THOUSANDS = {"الف": 1000, "الاف": 1000, "الفان": 2000, "الفين": 2000}

_TASHKEEL = re.compile(r"[\u064b-\u065f\u0670]")  # short vowels, shadda, sukun, dagger alef
_ARABIC_LETTERS = re.compile(r"[ء-ي]+")
_LATIN_WORDS = re.compile(r"[a-zà-ÿ]+(?:-[a-zà-ÿ]+)*", re.IGNORECASE)


def _value(text: str) -> float:
    return float(re.sub(r"[  ]", "", text).replace(",", "."))


def _ar_norm(word: str) -> str:
    word = _TASHKEEL.sub("", word)
    return (
        word.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ة", "ه")
        .replace("ى", "ي")
        .replace("ـ", "")
    )


def _ar_number(word: str) -> tuple[str, int] | None:
    """(kind, value) of one Arabic token, prefixes و / ال / وال removed; None if no number."""
    for prefix in ("", "و", "ال", "وال", "بال", "ب", "ل", "لل"):
        if prefix and not word.startswith(prefix):
            continue
        stem = word[len(prefix) :]
        if stem in _AR_UNITS:
            return "unit", _AR_UNITS[stem]
        if stem in _AR_ONE:
            return "one", 1
        if stem in _AR_TEN:
            return "ten", 10
        if stem in _AR_TENS:
            return "tens", _AR_TENS[stem]
        if stem in _AR_HUNDREDS:
            return "hundred", _AR_HUNDREDS[stem]
        if stem in _AR_THOUSANDS:
            return "thousand", _AR_THOUSANDS[stem]
    return None


def _arabic_values(text: str) -> set[float]:
    values: set[float] = set()
    current: list[tuple[str, int]] = []

    def close() -> None:
        if current:
            total = _ar_combine(current)
            if total:
                values.add(float(total))
        current.clear()

    for token in _ARABIC_LETTERS.findall(_ar_norm(text)):
        found = _ar_number(token)
        if found is None:
            close()
        else:
            current.append(found)
    close()
    return values


def _ar_combine(parts: list[tuple[str, int]]) -> int:
    total, pending = 0, 0
    for index, (kind, value) in enumerate(parts):
        if kind == "one":
            nxt = parts[index + 1][0] if index + 1 < len(parts) else None
            pending += 1 if nxt in ("ten", "tens") else 0
        elif kind == "ten":
            pending += 10
        elif kind == "thousand":
            total += max(pending, 1) * value if value == 1000 else value
            pending = 0
        else:
            pending += value
    return total + pending


def _french_values(text: str) -> set[float]:
    values: set[float] = set()
    words = [w.lower() for w in _LATIN_WORDS.findall(text)]
    current: list[str] = []

    def close() -> None:
        if current:
            total = _fr_combine(current)
            if total:
                values.add(float(total))
        current.clear()

    for index, token in enumerate(words):
        parts = token.split("-")
        numeric = all(p in _FR_WORDS or p in _FR_ONE or p in ("et", _FR_NINE) for p in parts)
        compound = len(parts) > 1 and any(p in _FR_WORDS for p in parts)
        if numeric and (compound or parts[0] in _FR_WORDS):
            current.extend(parts)
        elif token == "et" and current and index + 1 < len(words) and words[index + 1] in _FR_ONE:
            continue  # "vingt et un"
        elif token in _FR_ONE and current and words[index - 1] == "et":
            current.append(token)
        else:
            close()
    close()
    return values


def _fr_combine(parts: list[str]) -> int:
    total, current, previous = 0, 0, ""
    for part in parts:
        if part == "et":
            continue
        if part in _FR_ONE:
            current += 1
        elif part == _FR_NINE:
            current += 9
        elif part in ("cent", "cents"):
            current = max(current, 1) * 100
        elif part == "mille":
            total += max(current, 1) * 1000
            current = 0
        elif part in ("vingt", "vingts") and previous == "quatre":
            current += 80 - 4
        else:
            current += _FR_WORDS[part]
        previous = part
    return total + current


def numbers_in(text: str) -> set[float]:
    """Every number ``text`` states, in digits or in French or Arabic words."""
    plain = text.translate(_ARABIC_INDIC)
    values = {_value(m) for m in _DIGITS.findall(plain)}
    return values | _arabic_values(plain) | _french_values(plain)


def law_numbers(text: str) -> set[float]:
    """Values of law numbers ("65.99", "70.03") in ``text``, which are not quantities."""
    plain = text.translate(_ARABIC_INDIC)
    return {_value(m) for m in re.findall(r"(?<![\d.,])\d{2,3}\.\d{2}(?![\d.,])", plain)}


# Masculine duals are told from plurals ("العاملين", workers) only by a word list; feminine
# duals end in -تين / -تان ("محاولتين", two attempts; "مرتين", twice; "سنتين", two years).
_AR_MASCULINE_DUALS = {
    f"{stem}{ending}"
    for stem in ("يوم", "شهر", "اسبوع", "عام", "طرف", "شاهد", "عدل")
    for ending in ("ين", "ان")
}
_AR_PREFIXES = ("", "و", "ال", "وال", "ب", "بال", "ل", "لل")


def dual_two(text: str) -> set[float]:
    """{2} when ``text`` has an Arabic dual: a quote saying "بمحاولتين" states the number 2.

    Used for quotes only: read in a paragraph, every dual would have to be quoted.
    """
    for token in _ARABIC_LETTERS.findall(_ar_norm(text)):
        for prefix in _AR_PREFIXES:
            if prefix and not token.startswith(prefix):
                continue
            stem = token[len(prefix) :]
            if stem in _AR_MASCULINE_DUALS or (len(stem) >= 5 and stem.endswith(("تين", "تان"))):
                return {2.0}
    return set()
