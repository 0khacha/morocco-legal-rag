"""Per-law parsing settings: ``data/laws/<law_id>/parse.yaml``.

The manifest records provenance only (source, checksum, version). How a law's PDFs are
split into articles lives here. Every setting defaults to the Code du travail behavior, so
a law's file lists only what differs: the article heading word (المادة / الفصل), uppercase
French headings, extra ordinals, the hierarchy level names, the heading rules, and the
related texts whose articles the law points to.

Heading rules (off by default). A line shaped like an article heading is rejected only when
at least ``reject_when`` of these signals agree, so one signal alone never rejects a heading:

* ``small``: its type is smaller than ``min_size_ratio`` times the document's body size;
* ``margin``: it is not centered on the page (its center is more than ``center_tolerance``
  of the page width from the page center);
* ``not_rising``: its number does not come after the previous accepted article number.

Every rejected candidate is logged to the law's parse report (``parse_report.json``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

FR_LEVELS = ("Livre", "Titre", "Chapitre", "Section", "Sous-section")
AR_LEVELS = ("الكتاب", "القسم", "الباب", "الفرع", "القسم الفرعي")


class HeadingRules(BaseModel):
    """Combined signals that reject an article-heading candidate (see the module docstring)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = False
    min_size_ratio: float = Field(default=1.0, gt=0)
    center_tolerance: float = Field(default=0.15, gt=0, le=0.5)
    reject_when: int = Field(default=2, ge=2, le=3)
    allow_colon: bool = Field(
        default=False,
        description="Also consider 'Article 34:' as a candidate (so that it can be rejected "
        "and dropped instead of joining the previous article's text).",
    )
    drop_rejected: bool = Field(
        default=False, description="Drop a rejected candidate line instead of keeping it as text."
    )


class RelatedText(BaseModel):
    """Another text (e.g. an implementing decree) that the law's footnotes point to."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    law_id: str
    note_patterns: dict[str, str] = Field(
        description="Per language (ar, fr): a regex with a ``num`` group matching a reference "
        "to one of the text's articles in a footnote."
    )
    from_rejected_headings: bool = Field(
        default=False,
        description="Rejected heading candidates are excerpts of this text: link them too.",
    )
    trim_notes: bool = Field(
        default=False,
        description="Cut a footnote after its reference, dropping the quoted excerpt.",
    )
    link: bool = Field(
        default=True,
        description="Record the references as related_ids (off for a text that is not indexed).",
    )


class AmendmentRule(BaseModel):
    """Which footnotes count as amendments when flagging possibly outdated French text."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: Literal["any", "this_law"] = Field(
        default="any",
        description="any: every amendment note (Code du travail); this_law: only notes that "
        "name this law or its dahir, or that name no other text.",
    )
    this_law: list[str] = Field(
        default_factory=list, description="Regexes naming this law or its dahir in a note."
    )


class ExtraHeading(BaseModel):
    """A structural heading the level pattern does not match, e.g. "باب تمهيدي: أحكام عامة"."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    text: str = Field(description='The heading as it starts the line, e.g. "باب تمهيدي".')
    level: str = Field(description='The hierarchy level it opens, e.g. "الباب".')


class ParseProfile(BaseModel):
    """How one law's PDFs are split into articles."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    article_words_ar: list[str] = Field(default_factory=lambda: ["المادة"])
    article_number_space_optional: bool = Field(
        default=False, description='Also read "المادة1" (no space before the number) as a heading.'
    )
    article_words_fr: list[str] = Field(default_factory=lambda: ["Article"])
    fr_headings_ignore_case: bool = False
    fr_extra_ordinals: list[str] = Field(default_factory=list)
    levels_ar: list[str] = Field(default_factory=lambda: list(AR_LEVELS))
    extra_headings_ar: list[ExtraHeading] = Field(
        default_factory=list,
        description='Arabic headings without the definite article ("باب تمهيدي"), by level.',
    )
    levels_fr: list[str] = Field(default_factory=lambda: list(FR_LEVELS))
    heading_rules: HeadingRules = Field(default_factory=HeadingRules)
    related: list[RelatedText] = Field(default_factory=list)
    amendments: AmendmentRule = Field(default_factory=AmendmentRule)


DEFAULT_PROFILE = ParseProfile()


def load_profile(laws_dir: Path, law_id: str) -> ParseProfile:
    """The law's ``parse.yaml`` under ``laws_dir``, or the defaults when there is none."""
    path = laws_dir / law_id / "parse.yaml"
    if not path.is_file():
        return DEFAULT_PROFILE
    return ParseProfile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
