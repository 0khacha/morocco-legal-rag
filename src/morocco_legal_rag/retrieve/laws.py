"""Which laws a query names, and whether it asks for nothing but an article number.

The alias table (``LAW_ALIASES``, default ``data/laws/aliases.yaml``) maps each law id to
the ways users name it ("code de la famille", "مدونة الأسرة", "09-08"). Matching is on
folded text (case, accents, Arabic letter variants and diacritics) at word boundaries; an
alias written in capitals ("DOC") must match with that case, so the word "doc" in a
sentence does not name the Dahir des obligations et contrats.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

from morocco_legal_rag.article_ref import ArticleRef
from morocco_legal_rag.index.analyzers import tokens_for
from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import Language

# Words that only ask for an article's content ("que dit l'article 39 ?", "ماذا تنص عليه
# المادة 39؟"). A query with nothing else besides the reference is a bare article query.
ASKING_WORDS = frozenset(
    {
        # French (after the BM25 analyzer: accents folded, stopwords dropped)
        "dit", "dire", "prevoit", "prevoient", "contenu", "explique", "expliquer",
        "expliquez", "texte", "article", "articles", "art", "quoi", "consiste", "stipule",
        "enonce", "lire", "montre", "montrez", "donne", "donnez", "moi",
        # Arabic (after the BM25 analyzer: clitics and letter variants folded)
        "ماذا", "ما", "ماهو", "ماهي", "هو", "هي", "تنص", "ينص", "عليه", "عليها", "مضمون",
        "محتوي", "اشرح", "اشرحي", "لي", "نص", "تقول", "يقول", "فحوي", "مادة", "فصل", "من",
        "في", "عن", "هذه", "هذا",
        # Darija
        "شنو", "اشنو", "شنهو", "شرح", "قولي", "واش", "كتقول",
    }
)  # fmt: skip


def _fold(text: str) -> str:
    """Case, accents and Arabic letter variants folded; punctuation kept for boundaries."""
    folded = search_text(text, Language.AR).casefold()
    decomposed = unicodedata.normalize("NFD", folded)
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


class LawAliases:
    """The alias table, restricted to the laws in the index."""

    def __init__(
        self,
        aliases: dict[str, list[str]],
        indexed: set[str] | None = None,
        topics: dict[str, list[str]] | None = None,
    ) -> None:
        """Keep the laws that are indexed (all of them when ``indexed`` is None)."""
        self._patterns: list[tuple[str, re.Pattern[str], bool]] = []
        self._topics = {
            law: [re.compile(rf"(?<![\w]){re.escape(_fold(w))}(?![\w])") for w in words]
            for law, words in (topics or {}).items()
            if indexed is None or law in indexed
        }
        for law_id, names in aliases.items():
            if indexed is not None and law_id not in indexed:
                continue
            for name in names:
                exact = name.isupper()
                text = re.escape(name if exact else _fold(name))
                pattern = re.compile(rf"(?<![\w.]){text}(?![\w])")
                self._patterns.append((law_id, pattern, exact))

    @classmethod
    def load(cls, path: Path, indexed: set[str] | None = None) -> LawAliases:
        """Read the alias table (a law's entry is its alias list, or ``{aliases: [...]}``)."""
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        aliases = {
            law: [str(n) for n in (v["aliases"] if isinstance(v, dict) else v)]
            for law, v in data["laws"].items()
        }
        topics = {
            law: [str(w) for w in v.get("topics", [])]
            for law, v in data["laws"].items()
            if isinstance(v, dict)
        }
        return cls(aliases, indexed, topics)

    def by_topic(self, query: str, among: set[str]) -> list[str]:
        """Laws in ``among`` whose topic words occur in the query (sorted).

        Used when an article number exists in several laws and none is named: "المادة 14:
        الطلاق" points to the Code de la famille, "article 14, licenciement" to the Code du
        travail.
        """
        folded = _fold(query)
        return sorted(
            law for law in among if any(p.search(folded) for p in self._topics.get(law, []))
        )

    def named(self, query: str) -> list[str]:
        """Law ids the query names, in first-match order."""
        folded = _fold(query)
        found: dict[str, int] = {}
        for law_id, pattern, exact in self._patterns:
            match = pattern.search(query if exact else folded)
            if match is not None:
                found[law_id] = min(match.start(), found.get(law_id, match.start()))
        return sorted(found, key=lambda law: found[law])


def is_bare_article_query(query: str, refs: list[ArticleRef]) -> bool:
    """True when the query asks only for article numbers ("article 14 ?", "المادة 14").

    The references are cut out and what is left must be asking words only.
    """
    if not refs:
        return False
    rest = query
    for ref in sorted(refs, key=lambda r: -r.start):
        rest = rest[: ref.start] + " " + rest[ref.end :]
    tokens = set(tokens_for(Language.FR, rest, ar_prefixes=True, fr_analyzer=True))
    tokens |= set(tokens_for(Language.AR, rest, ar_prefixes=True, fr_analyzer=True))
    return all(t in ASKING_WORDS or t.isdigit() for t in tokens)


_CONTRACTED = {"le": "du", "la": "de la", "l'": "de l'", "les": "des"}


@dataclass(frozen=True)
class FrenchName:
    """How French prose names a law: its article (le, la, l') and a short name."""

    article: str
    name: str

    @property
    def of(self) -> str:
        """The name after "de": "de la loi n° 09-08", "du décret n° 2-09-165"."""
        joiner = "" if self.article.endswith("'") else " "
        return f"{_CONTRACTED.get(self.article, 'de ' + self.article)}{joiner}{self.name}"


def load_french_names(path: Path) -> dict[str, FrenchName]:
    """The ``fr`` entry of every law in the alias table that has one."""
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {
        law: FrenchName(str(v["fr"]["article"]), str(v["fr"]["name"]))
        for law, v in data["laws"].items()
        if isinstance(v, dict) and "fr" in v
    }


def load_personal_case(path: Path) -> dict[str, list[str]]:
    """Per law, the Arabic hierarchy headings of its sensitive parts (``personal_case``)."""
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {
        law: [str(h) for h in v["personal_case"]]
        for law, v in data["laws"].items()
        if isinstance(v, dict) and v.get("personal_case")
    }
