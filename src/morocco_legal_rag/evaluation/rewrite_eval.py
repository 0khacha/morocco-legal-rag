"""Checking query rewrites against human MSA references (``mlrag eval-rewrite``).

``data/eval/rewrite_gold.yaml`` holds Darija and Arabizi questions with the MSA question a
human would write (``msa_reference``). A rewrite passes when:

- **key legal terms** are kept: every ``key_terms`` entry appears in the rewrite (all its
  words, Arabic search folding and prefixes ignored), or, when ``key_terms`` is empty, at
  least 60 % of the reference's words do (the key-fact rule of the main evaluation);
- **every number** of the reference appears in the rewrite;
- **no number is added**: the rewrite has no number found in neither the question nor the
  reference.

Numbers are digits (Western or Arabic-Indic) and single number words (one to twelve, the
tens, "hundred", "thousand"; Arabic, French and common Darija/Arabizi forms). Compound
number words ("ثماني عشرة") are not parsed: write numbers as digits in references. "No new
fact" is checked through numbers only: a judge model can check more later, and it must not
be the rewriter model being judged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from morocco_legal_rag.evaluation.harness import key_fact_covered
from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.lang.arabizi import fold
from morocco_legal_rag.schemas import Language


class RewritePair(BaseModel):
    """A Darija or Arabizi question and the MSA question a human would search with."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^r[0-9]{3}$")
    golden_id: str | None = None
    language: Literal["darija", "arabizi"]
    question: str = Field(min_length=1)
    msa_reference: str = ""
    key_terms: list[str] = Field(default_factory=list)
    notes: str | None = None

    @property
    def filled(self) -> bool:
        """The reference has been written."""
        return bool(self.msa_reference.strip())


class RewriteGold(BaseModel):
    """The ``rewrite_gold.yaml`` file."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    pairs: list[RewritePair]

    @classmethod
    def load(cls, path: Path) -> RewriteGold:
        """Read and validate the file."""
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


_AR_DIGITS = "".join(chr(0x0660 + i) for i in range(10))  # Arabic-Indic 0-9
_ANY_DIGIT = f"[0-9{_AR_DIGITS}]"
# A number not glued to letters ("sa3at" and "3am" are Arabizi words), or with a unit.
_DIGITS = re.compile(rf"(?<![^\W\d_])({_ANY_DIGIT}+(?:[.,]{_ANY_DIGIT}+)?)([^\W\d_]*)")
# "wa-8" (and 8), "bi-500" (for 500): an Arabic one-letter prefix glued to a number.
_GLUED_PREFIX = re.compile(rf"(?<![^\W\d_])([\u0648\u0628\u0644])(?={_ANY_DIGIT})")
_UNITS = frozenset({"", "h", "dh", "dhs", "mad", "an", "ans", "j", "km", "kg", "m", "mn", "min"})
_ARABIC_INDIC = str.maketrans(_AR_DIGITS, "0123456789")
NUMBER_WORDS: dict[str, int] = {
    # Arabic (MSA), masculine and feminine forms
    "واحد": 1, "واحدة": 1, "اثنان": 2, "اثنين": 2, "اثنتان": 2, "اثنتين": 2,
    "ثلاث": 3, "ثلاثة": 3, "أربع": 4, "أربعة": 4, "خمس": 5, "خمسة": 5, "ست": 6, "ستة": 6,
    "سبع": 7, "سبعة": 7, "ثمان": 8, "ثماني": 8, "ثمانية": 8, "تسع": 9, "تسعة": 9,
    "عشر": 10, "عشرة": 10, "عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30,
    "أربعون": 40, "أربعين": 40, "خمسون": 50, "خمسين": 50, "ستون": 60, "ستين": 60,
    "مائة": 100, "مئة": 100, "ألف": 1000,
    # Darija in Arabic script
    "جوج": 2, "تلاتة": 3, "ربعة": 4,
    # French
    "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
    "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "vingt": 20,
    "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100, "mille": 1000,
    # Arabizi
    "wahed": 1, "wa7ed": 1, "juj": 2, "jouj": 2, "zouj": 2, "tlata": 3, "rb3a": 4,
    "khmsa": 5, "setta": 6, "sb3a": 7, "tmnya": 8, "ts3od": 9, "3achra": 10,
}  # fmt: skip
_FOLDED_WORDS = {fold(word): value for word, value in NUMBER_WORDS.items()}
_WORD = re.compile(r"[^\W\d_]+")


def numbers(text: str) -> set[str]:
    """The numbers in ``text``, as canonical strings ("17", "6000", "2")."""
    found: set[str] = set()
    text = _GLUED_PREFIX.sub(r"\1 ", text)
    for match in _DIGITS.finditer(text):
        if fold(match.group(2)) not in _UNITS:
            continue
        value = match.group(1).translate(_ARABIC_INDIC).replace(",", ".")
        found.add(value.rstrip("0").rstrip(".") if "." in value else str(int(value)))
    for word in _WORD.findall(fold(text)):
        for candidate in (word, word.removeprefix("و"), word.removeprefix("ال")):
            if candidate in _FOLDED_WORDS:
                found.add(str(_FOLDED_WORDS[candidate]))
                break
    return found


def _language(text: str) -> Language:
    arabic = sum(1 for c in text if "؀" <= c <= "ۿ")
    return (
        Language.AR
        if arabic >= sum(1 for c in text if c.isascii() and c.isalpha())
        else Language.FR
    )


def term_present(term: str, rewrite: str) -> bool:
    """Every word of ``term`` is in ``rewrite`` (search folding and prefixes ignored)."""
    language = _language(term)
    wanted = set(tokens_for(language, term, ar_prefixes=True, fr_analyzer=True))
    found = set(tokens_for(language, rewrite, ar_prefixes=True, fr_analyzer=True))
    return bool(wanted) and wanted <= found


@dataclass
class PairResult:
    """The checks of one pair."""

    id: str
    question: str
    reference: str
    rewrite: str | None
    missing_terms: list[str] = field(default_factory=list)
    terms_share_ok: bool = True
    missing_numbers: list[str] = field(default_factory=list)
    added_numbers: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """Terms kept, numbers kept, nothing added."""
        return (
            self.rewrite is not None
            and not self.missing_terms
            and self.terms_share_ok
            and not self.missing_numbers
            and not self.added_numbers
        )

    def reasons(self) -> list[str]:
        """Why the pair failed, in words."""
        if self.rewrite is None:
            return ["no rewrite (the question was searched as typed)"]
        out = []
        if self.missing_terms:
            out.append("missing key terms: " + ", ".join(self.missing_terms))
        if not self.terms_share_ok:
            out.append("fewer than 60 % of the reference's words")
        if self.missing_numbers:
            out.append("missing numbers: " + ", ".join(self.missing_numbers))
        if self.added_numbers:
            out.append("added numbers: " + ", ".join(self.added_numbers))
        return out


def check_pair(pair: RewritePair, rewrite: str | None) -> PairResult:
    """Check one rewrite against its reference (the pair must be filled)."""
    result = PairResult(pair.id, pair.question, pair.msa_reference, rewrite)
    if rewrite is None:
        return result
    if pair.key_terms:
        result.missing_terms = [t for t in pair.key_terms if not term_present(t, rewrite)]
    else:
        result.terms_share_ok = key_fact_covered(pair.msa_reference, rewrite, Language.AR)
    wanted = numbers(pair.msa_reference)
    got = numbers(rewrite)
    result.missing_numbers = sorted(wanted - got, key=_number_key)
    result.added_numbers = sorted(got - wanted - numbers(pair.question), key=_number_key)
    return result


def _number_key(value: str) -> tuple[float, str]:
    try:
        return (float(value), value)
    except ValueError:
        return (float("inf"), value)


@dataclass
class RewriteReport:
    """Results over the filled pairs."""

    rewriter: str
    total: int
    results: list[PairResult]

    @property
    def filled(self) -> int:
        """Pairs with a reference."""
        return len(self.results)

    @property
    def pass_rate(self) -> float | None:
        """Share of filled pairs that pass."""
        return sum(r.passed for r in self.results) / len(self.results) if self.results else None

    def render(self) -> list[str]:
        """The report as lines for the terminal."""
        lines = [f"rewriter: {self.rewriter}; {self.filled} of {self.total} pairs have a reference"]
        if not self.results:
            lines.append("nothing to check: fill msa_reference in data/eval/rewrite_gold.yaml")
            return lines
        passed = sum(r.passed for r in self.results)
        lines.append(f"pass rate: {passed}/{self.filled} ({self.pass_rate:.0%})")
        failures = [r for r in self.results if not r.passed]
        if failures:
            lines += ["", "failures:"]
            for r in failures:
                lines += [
                    f"- {r.id}: {r.question}",
                    f"    reference: {r.reference}",
                    f"    rewrite:   {r.rewrite or '-'}",
                    *[f"    {reason}" for reason in r.reasons()],
                ]
        return lines
