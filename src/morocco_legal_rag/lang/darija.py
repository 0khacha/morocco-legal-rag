"""Darija queries: detection and lexicon-based rewriting to MSA (query side only).

Detection is a heuristic: a query in Arabic script that contains a common Darija marker
(ديال, شنو, واش, فين, علاش, بزاف…), or at least two lexicon terms, is Darija (one term is
not enough: some, like "طردني", are MSA too). Only a Darija query is rewritten: lexicon
terms are replaced by their MSA equivalent, using only entries whose ``status`` is
``reviewed``; the original query is always searched too.

Matching works on folded text (the search folding of ``search_text``) and ignores a
leading clitic + article, so "السيمانة" matches "فالسيمانة". Multi-word terms match
longest first.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from morocco_legal_rag.index.analyzers import strip_ar_prefix
from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import Language

DARIJA_MARKERS: frozenset[str] = frozenset(
    [
        "ديال",
        "ديالي",
        "ديالك",
        "ديالو",
        "ديالها",
        "ديالنا",
        "ديالهم",
        "شنو",
        "شنوا",
        "واش",
        "فين",
        "علاش",
        "بزاف",
        "كيفاش",
        "شحال",
        "دابا",
        "بغيت",
        "بغا",
        "خاصني",
        "خاصك",
        "ماشي",
        "واخا",
        "عافاك",
        "شي",
        "غادي",
        "كاين",
        "كاينة",
        "كاينين",
        "راه",
        "راني",
        "مزيان",
        "هادي",
        "هادا",
        "هادو",
        "ديما",
        "مابغاش",
        "مافهمتش",
    ]
)
"""Common Darija function words and expressions (as typed; folded before matching)."""

_TOKEN = re.compile(r"[\u0621-\u064a\u0660-\u0669]+")


class LexiconEntry(BaseModel):
    """One Darija term and its MSA (and French) equivalent."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    darija: str = Field(min_length=1)
    msa: str = Field(min_length=1)
    fr: str = Field(min_length=1)
    # unreviewed -> ai-reviewed (checked by an AI reviewer) or needs-human or rejected ->
    # reviewed. Only "reviewed" (a human's sign-off) rewrites queries.
    status: Literal["unreviewed", "ai-reviewed", "needs-human", "rejected", "reviewed"]
    review_note: str | None = None
    # Arabizi (Latin-letter) spellings of the Darija term, reviewed on their own: unreviewed
    # variants detect Arabizi, only reviewed ones rewrite queries (see lang/arabizi.py).
    arabizi: list[str] = Field(default_factory=list)
    arabizi_status: Literal["unreviewed", "ai-reviewed", "needs-human", "reviewed"] = "unreviewed"


class Lexicon(BaseModel):
    """The Darija → MSA lexicon (``data/lexicons/darija_msa.yaml``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    entries: list[LexiconEntry] = Field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> Lexicon:
        """Read and validate a lexicon file."""
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))

    def rewrites_arabizi(self, entry: LexiconEntry) -> bool:
        """Whether the entry's Arabizi variants rewrite queries (reviewed term and variants)."""
        return entry.status == "reviewed" and entry.arabizi_status == "reviewed"

    @property
    def reviewed(self) -> list[LexiconEntry]:
        """The entries allowed to rewrite queries."""
        return [e for e in self.entries if e.status == "reviewed"]


@dataclass(frozen=True)
class DarijaAnalysis:
    """What the Darija heuristics found in a query.

    Attributes:
        is_darija: The query looks like Darija.
        markers: Darija markers found (folded forms).
        terms: Lexicon terms found (any status), as written in the lexicon.
        rewritten: The query with reviewed terms replaced by MSA, or None if no reviewed
            term matched.
        is_arabizi: Darija written in Latin letters (also ``is_darija``; see
            :mod:`~morocco_legal_rag.lang.arabizi`).
        french_words: French words an Arabizi query mixes in ("congé", "préavis").
    """

    is_darija: bool
    markers: list[str] = field(default_factory=list)
    terms: list[str] = field(default_factory=list)
    rewritten: str | None = None
    is_arabizi: bool = False
    french_words: list[str] = field(default_factory=list)


def _fold(word: str) -> str:
    return search_text(word, Language.AR)


def _core(word: str) -> str:
    return strip_ar_prefix(_fold(word))


_FOLDED_MARKERS = frozenset(_fold(m) for m in DARIJA_MARKERS)
MIN_TERMS_WITHOUT_MARKER = 2


@dataclass(frozen=True)
class _Pattern:
    cores: tuple[str, ...]
    entry: LexiconEntry


def analyze(query: str, lexicon: Lexicon | None) -> DarijaAnalysis:
    """Detect Darija and rewrite reviewed lexicon terms to MSA.

    Args:
        query: The user's question.
        lexicon: The Darija lexicon, or None to only look for markers.

    Returns:
        The analysis. A query with no Arabic letters is Darija only as Arabizi.
    """
    tokens = list(_TOKEN.finditer(query))
    if not tokens:
        from morocco_legal_rag.lang.arabizi import analyze_arabizi

        latin = analyze_arabizi(query, lexicon)
        return DarijaAnalysis(
            is_darija=latin.is_arabizi,
            markers=latin.markers + latin.digit_words,
            terms=latin.terms,
            rewritten=latin.rewritten,
            is_arabizi=latin.is_arabizi,
            french_words=latin.french_words,
        )
    folded = [_fold(t.group()) for t in tokens]
    cores = [strip_ar_prefix(f) for f in folded]
    markers = list(dict.fromkeys(f for f in folded if f in _FOLDED_MARKERS))

    patterns = sorted(
        (
            _Pattern(tuple(_core(w) for w in e.darija.split()), e)
            for e in (lexicon.entries if lexicon else [])
            if e.status != "rejected"
        ),
        key=lambda p: -len(p.cores),
    )
    terms: list[str] = []
    replacements: list[tuple[int, int, str]] = []  # character span in query, MSA text
    i = 0
    while i < len(tokens):
        for pattern in patterns:
            n = len(pattern.cores)
            if tuple(cores[i : i + n]) == pattern.cores:
                terms.append(pattern.entry.darija)
                if pattern.entry.status == "reviewed":
                    replacements.append(
                        (tokens[i].start(), tokens[i + n - 1].end(), pattern.entry.msa)
                    )
                i += n
                break
        else:
            i += 1

    terms = list(dict.fromkeys(terms))
    # A single lexicon term can be MSA too ("طردني"): it takes a marker or two terms.
    is_darija = bool(markers) or len(terms) >= MIN_TERMS_WITHOUT_MARKER
    rewritten = None
    if replacements and is_darija:
        parts, cursor = [], 0
        for start, end, msa in replacements:
            parts += [query[cursor:start], msa]
            cursor = end
        rewritten = "".join([*parts, query[cursor:]])
    return DarijaAnalysis(is_darija=is_darija, markers=markers, terms=terms, rewritten=rewritten)
