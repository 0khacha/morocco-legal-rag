"""Out-of-scope detection: questions about nearby legal domains that are not indexed.

The domains, their trigger terms (French, MSA, Darija) and the laws that would cover them
come from a data file (``SCOPE_FILE``, default ``data/scope/out_of_scope.yaml``); nothing is
hardcoded here. A question matches a domain when its tokens contain a domain's terms
(same analyzers as BM25: accents and Arabic clitics folded, so "بالضريبة" matches "ضريبة").
Strong terms count 2, weak terms 1; a score of 2 or more is a strong match.

The check never blocks an indexed law:

* a domain is switched off as soon as one of its ``law_ids`` is in the index;
* named-article questions are never checked;
* the answerer acts only when retrieval is already weak (below ``REFUSAL_THRESHOLD``),
  or on a strong match with no confident in-scope hit (top score under
  ``SCOPE_CONFIDENT_SCORE``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.schemas import Language

STRONG_MATCH = 2


class TermLists(BaseModel):
    """Trigger terms of one strength, per language (Darija is tokenized as Arabic)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    fr: list[str] = Field(default_factory=list)
    ar: list[str] = Field(default_factory=list)
    darija: list[str] = Field(default_factory=list)

    def items(self) -> list[tuple[Language, str]]:
        """Every term with the analyzer language it is tokenized with."""
        return [(Language.FR, t) for t in self.fr] + [
            (Language.AR, t) for t in [*self.ar, *self.darija]
        ]


class Domain(BaseModel):
    """A legal domain that is not (yet) indexed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: dict[Literal["fr", "ar"], str]
    law_ids: list[str] = Field(default_factory=list)
    strong: TermLists = Field(default_factory=TermLists)
    weak: TermLists = Field(default_factory=TermLists)


class ScopeFile(BaseModel):
    """The whole scope file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    domains: list[Domain]


@dataclass(frozen=True)
class ScopeMatch:
    """The best-matching out-of-scope domain for a question."""

    domain: Domain
    score: int
    terms: list[str]

    @property
    def strong(self) -> bool:
        """Strong enough to refuse even when retrieval found something mid-scoring."""
        return self.score >= STRONG_MATCH


def _tokens(text: str, language: Language) -> list[str]:
    return tokens_for(language, text, ar_prefixes=True, fr_analyzer=True)


def _contains(haystack: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(haystack[i : i + n] == needle for i in range(len(haystack) - n + 1))


class Scope:
    """Matches questions against the out-of-scope domains whose laws are not indexed."""

    def __init__(self, domains: list[Domain], indexed_law_ids: set[str] | None = None) -> None:
        """Keep the domains none of whose laws is indexed."""
        indexed = indexed_law_ids or set()
        self.domains = [d for d in domains if not indexed & set(d.law_ids)]
        self._terms: dict[str, list[tuple[int, str, list[str]]]] = {}
        for d in self.domains:
            seen: set[tuple[str, ...]] = set()
            terms = self._terms.setdefault(d.id, [])
            for weight, lists in ((STRONG_MATCH, d.strong), (1, d.weak)):
                for language, term in lists.items():
                    needle = _tokens(term, language)
                    if needle and tuple(needle) not in seen:  # a term listed twice counts once
                        seen.add(tuple(needle))
                        terms.append((weight, term, needle))

    @classmethod
    def load(cls, path: Path, indexed_law_ids: set[str] | None = None) -> Scope:
        """Read the scope file."""
        data = ScopeFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        return cls(data.domains, indexed_law_ids)

    def match(self, question: str) -> ScopeMatch | None:
        """The domain with the highest score (ties: file order), or None."""
        tokens = {lang: _tokens(question, lang) for lang in (Language.FR, Language.AR)}
        best: ScopeMatch | None = None
        for domain in self.domains:
            found = [
                (weight, term)
                for weight, term, needle in self._terms[domain.id]
                if _contains(tokens[Language.FR], needle) or _contains(tokens[Language.AR], needle)
            ]
            score = sum(w for w, _ in found)
            if score and (best is None or score > best.score):
                best = ScopeMatch(domain, score, [t for _, t in found])
        return best
