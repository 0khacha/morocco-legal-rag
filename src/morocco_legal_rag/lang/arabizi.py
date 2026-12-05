"""Arabizi: Darija written in Latin letters, with digits for Arabic sounds.

Most Moroccans type Darija this way: "wach lpatron y9der yjrini bla sbab?". Without this
module such a query looks French (Latin script) and is searched in French only.

Detection (before the Latin-script -> French default) counts three signals on folded
tokens (lowercase, accents removed):

- **digit words**: a digit used as a letter inside a word (3 for ع, 7 for ح, 9 for ق,
  2 for ء, 5 for خ, 8 for the letter heh: "sa3at", "y9der", "3lach"); "21h", "2ème" or
  "8000dh" are numbers, not letters;
- **markers**: Darija function words that are not French ("dyal", "wach", "kifach",
  "bghit", "khasni", "kayn", "machi", "bzaf", "m3a"...);
- **lexicon hits**: an Arabizi variant of a lexicon term ("lkhedma", "mrati"), counted only
  when the variant is not also a French word ("patron", "contrat" are both).

A query is Arabizi with one marker, or two signals of any kind. French words never count,
so a French question is never flagged (tested on every French golden question).

Rewriting (:class:`~morocco_legal_rag.retrieve.rewrite.MockRewriter`) builds an MSA query from
the lexicon hits whose Arabizi variants are reviewed, drops the markers and keeps the
remaining words; the original is always searched too, on both the Arabic and the French
index. The Gemini rewriter (retrieve/llm_rewrite.py) does much better, behind the same interface.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from morocco_legal_rag.lang.darija import Lexicon, LexiconEntry

_TOKEN = re.compile(r"[a-z0-9]+")
_LETTER_DIGITS = frozenset("235789")
# A number with a unit or an ordinal suffix: "21h", "2eme", "1er", "8000dh", "3ans".
_NUMBER = re.compile(
    r"\d+(?:h|e|er|re|eme|ieme|nd|nde|min|mn|s|km|kg|g|m|cm|mm|dh|dhs|mad|an|ans|j|jours?|"
    r"mois|x|k|m2|pct)?"
)

STRONG_MARKERS: frozenset[str] = frozenset(
    [
        "dyal",
        "dial",
        "dyali",
        "dyalek",
        "dyalk",
        "dyalo",
        "dyalou",
        "dyalha",
        "dyalna",
        "dyalkom",
        "dyalhom",
        "wach",
        "wash",
        "wech",
        "chno",
        "chnou",
        "chnu",
        "shno",
        "achno",
        "kifach",
        "kifash",
        "kifech",
        "3lach",
        "3lash",
        "3lech",
        "bghit",
        "bghiti",
        "bgha",
        "bghat",
        "bghina",
        "khasni",
        "khassni",
        "khask",
        "khasso",
        "khassha",
        "khasshom",
        "khasna",
        "kayn",
        "kayna",
        "kaynin",
        "kayen",
        "machi",
        "bzaf",
        "bzzaf",
        "m3a",
        "m3ak",
        "m3ah",
        "m3aha",
        "chhal",
        "ch7al",
        "sh7al",
        "daba",
        "ghadi",
        "ghan",
        "rah",
        "rani",
        "rak",
        "raha",
        "wakha",
        "hadchi",
        "hada",
        "hadi",
        "hadou",
        "mzyan",
        "mzyana",
        "3ndi",
        "3andi",
        "3ndek",
        "3ndo",
        "3ndha",
        "3ndna",
        "fach",
        "imta",
        "emta",
        "ila",
        "wla",
        "bach",
        "chkon",
        "chkoun",
        "ach",
    ]
)
"""Darija function words in Latin letters that are not French words."""

WEAK_MARKERS: frozenset[str] = frozenset({"f", "fl", "fel", "l", "w", "b", "mn", "li", "lli"})
"""Short Darija words dropped from the MSA rewrite, but too short to detect Arabizi."""

FRENCH_WORDS: frozenset[str] = frozenset(
    [
        "a",
        "au",
        "aux",
        "avec",
        "avant",
        "apres",
        "alors",
        "au-dela",
        "aussi",
        "autre",
        "autres",
        "avoir",
        "ai",
        "as",
        "avez",
        "avons",
        "ont",
        "bien",
        "bon",
        "car",
        "ce",
        "ceci",
        "cela",
        "celle",
        "celui",
        "ces",
        "cet",
        "cette",
        "chez",
        "comme",
        "comment",
        "combien",
        "contre",
        "dans",
        "de",
        "des",
        "depuis",
        "deux",
        "dois",
        "doit",
        "doivent",
        "donc",
        "dont",
        "du",
        "elle",
        "elles",
        "en",
        "encore",
        "entre",
        "est",
        "et",
        "etre",
        "eu",
        "fait",
        "faire",
        "faut",
        "fin",
        "fois",
        "il",
        "ils",
        "je",
        "jusqu",
        "la",
        "le",
        "les",
        "leur",
        "leurs",
        "lui",
        "ma",
        "mais",
        "me",
        "mes",
        "meme",
        "moi",
        "moins",
        "mon",
        "ne",
        "ni",
        "nos",
        "notre",
        "nous",
        "on",
        "ont",
        "ou",
        "par",
        "pas",
        "pendant",
        "peu",
        "peut",
        "peuvent",
        "plus",
        "pour",
        "pourquoi",
        "puis",
        "puisque",
        "quand",
        "que",
        "quel",
        "quelle",
        "quelles",
        "quels",
        "qui",
        "quoi",
        "sa",
        "sans",
        "se",
        "ses",
        "si",
        "son",
        "sont",
        "sous",
        "sur",
        "ta",
        "te",
        "tes",
        "toi",
        "ton",
        "tous",
        "tout",
        "toute",
        "toutes",
        "tres",
        "trois",
        "tu",
        "un",
        "une",
        "vers",
        "vos",
        "votre",
        "vous",
        "y",
        "oui",
        "non",
        "apres-midi",
        "jour",
        "jours",
        "mois",
        "an",
        "ans",
        "annee",
        "accident",
        "acte",
        "attestation",
        "cdd",
        "cdi",
        "chantier",
        "chef",
        "conge",
        "conges",
        "contrat",
        "contrats",
        "demission",
        "divorce",
        "employe",
        "employee",
        "employeur",
        "entreprise",
        "greve",
        "heure",
        "heures",
        "impot",
        "indemnite",
        "licenciement",
        "loi",
        "mariage",
        "maternite",
        "paie",
        "patron",
        "payee",
        "paye",
        "poste",
        "preavis",
        "prime",
        "publicitaires",
        "retraite",
        "salaire",
        "salarie",
        "salariee",
        "sms",
        "societe",
        "sup",
        "supplementaires",
        "syndicat",
        "travail",
        "travailler",
        "code",
        "article",
        "droit",
        "droits",
        "enfant",
        "enfants",
        "femme",
        "mari",
    ]
)
"""Common French words, and the French loanwords Arabizi borrows: never Arabizi evidence."""


def fold(text: str) -> str:
    """Lowercase without accents ("Congé" -> "conge")."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def tokens(text: str) -> list[str]:
    """Folded Latin words and digit groups ("l'attestation" -> "l", "attestation")."""
    return _TOKEN.findall(fold(text))


def is_digit_word(token: str) -> bool:
    """A word with a digit used as a letter ("sa3at", "3lach"), not a number with a unit."""
    has_letter = any(c.isalpha() for c in token)
    has_digit = any(c in _LETTER_DIGITS for c in token)
    return has_letter and has_digit and _NUMBER.fullmatch(token) is None


@dataclass(frozen=True)
class ArabiziHit:
    """A lexicon term found in the query: its token span and the variant that matched."""

    start: int
    length: int
    entry: LexiconEntry
    variant: str


@dataclass(frozen=True)
class ArabiziAnalysis:
    """What the Arabizi heuristics found in a query (tokens are folded)."""

    is_arabizi: bool
    markers: list[str] = field(default_factory=list)
    digit_words: list[str] = field(default_factory=list)
    terms: list[str] = field(default_factory=list)  # lexicon terms (the Darija spelling)
    french_words: list[str] = field(default_factory=list)
    rewritten: str | None = None


def _variants(lexicon: Lexicon | None) -> list[tuple[tuple[str, ...], LexiconEntry, str]]:
    """Every variant as folded tokens, longest first, with ``l``-glued forms of single words."""
    found: list[tuple[tuple[str, ...], LexiconEntry, str]] = []
    for entry in lexicon.entries if lexicon else []:
        if entry.status == "rejected":
            continue
        for variant in entry.arabizi:
            words = tuple(tokens(variant))
            if not words:
                continue
            found.append((words, entry, variant))
            if len(words) == 1 and not words[0].startswith("l"):
                found.append((("l" + words[0],), entry, variant))  # "lconge", "lkhedma"
    return sorted(found, key=lambda item: -len(item[0]))


def find_hits(words: list[str], lexicon: Lexicon | None) -> list[ArabiziHit]:
    """Lexicon terms in ``words``, left to right, longest variant first."""
    patterns = _variants(lexicon)
    hits: list[ArabiziHit] = []
    i = 0
    while i < len(words):
        for pattern, entry, variant in patterns:
            n = len(pattern)
            if tuple(words[i : i + n]) == pattern:
                hits.append(ArabiziHit(i, n, entry, variant))
                i += n
                break
        else:
            i += 1
    return hits


def analyze_arabizi(query: str, lexicon: Lexicon | None) -> ArabiziAnalysis:
    """Detect Arabizi and build the MSA rewrite from reviewed lexicon variants.

    Args:
        query: The user's question (Latin script; Arabic-script queries are not Arabizi).
        lexicon: The Darija lexicon with its ``arabizi`` variants, or None.

    Returns:
        The analysis; ``rewritten`` is None unless a reviewed variant matched.
    """
    words = tokens(query)
    markers = list(dict.fromkeys(w for w in words if w in STRONG_MARKERS))
    digit_words = list(dict.fromkeys(w for w in words if is_digit_word(w)))
    hits = find_hits(words, lexicon)
    evidence = [
        h for h in hits if " ".join(words[h.start : h.start + h.length]) not in FRENCH_WORDS
    ]
    signals = len(set(markers) | set(digit_words) | {h.variant for h in evidence})
    is_arabizi = bool(markers) or signals >= 2
    if not is_arabizi:
        return ArabiziAnalysis(is_arabizi=False)
    french = list(dict.fromkeys(w for w in words if w in FRENCH_WORDS and len(w) >= 4))
    terms = list(dict.fromkeys(h.entry.darija for h in hits))
    reviewed = {
        h.start: h for h in hits if lexicon is not None and lexicon.rewrites_arabizi(h.entry)
    }
    rewritten = None
    if reviewed:
        parts: list[str] = []
        i = 0
        while i < len(words):
            hit = reviewed.get(i)
            if hit is not None:
                parts.append(hit.entry.msa)
                i += hit.length
                continue
            word = words[i]
            if word not in STRONG_MARKERS and word not in WEAK_MARKERS:
                parts.append(word)
            i += 1
        rewritten = " ".join(parts)
    return ArabiziAnalysis(
        is_arabizi=True,
        markers=markers,
        digit_words=digit_words,
        terms=terms,
        french_words=french,
        rewritten=rewritten,
    )
