"""The golden question set (``data/eval/golden.yaml``) and its quality checks.

Each entry is a question phrased like a real worker, employer or HR person, with the
articles that answer it and the key facts a correct answer must contain. Only entries with
``status: reviewed`` count in the metrics.

The leakage check flags a question that shares a run of 5 or more consecutive words with
the text (Arabic or French) of an article it expects: such a question was copied from the
law rather than asked in a person's own words, and would overstate retrieval quality.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from morocco_legal_rag.article_ref import find_article_refs, split_article_key
from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import Article, Language

# arabizi: Darija written in Latin letters ("wach lpatron y9der yjrini?").
GoldenLanguage = Literal["fr", "ar", "darija", "arabizi"]
GoldenType = Literal["single", "multi_article", "named_article", "no_answer"]
# draft -> ai-reviewed (checked by an AI reviewer) or needs-human or rejected -> reviewed.
# Only "reviewed" (a human's sign-off) counts in the metrics; "rejected" never runs.
GoldenStatus = Literal["draft", "ai-reviewed", "needs-human", "rejected", "reviewed"]
# The least-reviewed status an evaluation accepts ("draft": every entry but the rejected).
MinStatus = Literal["reviewed", "ai-reviewed", "draft"]
LEAK_RUN = 5
BATCH_SIZE = 20

_WORD = re.compile(r"\w+")


class GoldenEntry(BaseModel):
    """One golden question."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    id: str = Field(pattern=r"^g\d{3}$")
    question: str = Field(min_length=5)
    language: GoldenLanguage
    expected_articles: list[str]
    key_facts: list[str]
    type: GoldenType
    status: GoldenStatus = "draft"
    notes: str | None = None
    review_note: str | None = None

    @field_validator("expected_articles")
    @classmethod
    def _article_ids(cls, value: list[str]) -> list[str]:
        """Law-qualified article IDs in canonical form ("code-du-travail:16-bis")."""
        return [":".join(split_article_key(key)) for key in value]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status == "rejected" and not self.review_note:
            msg = f"{self.id}: a rejected entry needs a review_note saying why"
            raise ValueError(msg)
        if self.type == "no_answer":
            if self.expected_articles or self.key_facts:
                msg = f"{self.id}: a no_answer entry has no expected articles or key facts"
                raise ValueError(msg)
            return self
        if not self.expected_articles or not self.key_facts:
            msg = f"{self.id}: expected_articles and key_facts are required"
            raise ValueError(msg)
        if self.type == "multi_article" and len(self.expected_articles) < 2:
            msg = f"{self.id}: a multi_article entry expects at least 2 articles"
            raise ValueError(msg)
        if self.type == "named_article":
            named = {r.number for r in find_article_refs(self.question)}
            expected = {split_article_key(key)[1] for key in self.expected_articles}
            if not named or not named <= expected:
                msg = f"{self.id}: a named_article question must name its expected articles"
                raise ValueError(msg)
        return self


class GoldenSet(BaseModel):
    """The whole golden set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    entries: list[GoldenEntry]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        ids = [e.id for e in self.entries]
        if len(set(ids)) != len(ids):
            msg = "golden set ids must be unique"
            raise ValueError(msg)
        return self

    @property
    def reviewed(self) -> list[GoldenEntry]:
        """The entries that count in the metrics."""
        return [e for e in self.entries if e.status == "reviewed"]

    def at_least(
        self, min_status: MinStatus, languages: list[str] | None = None
    ) -> list[GoldenEntry]:
        """The entries an evaluation with ``--min-status min_status`` uses.

        ``languages``: only entries in these golden languages (``--language``).
        """
        if min_status == "draft":
            entries = self.runnable
        else:
            allowed = {"reviewed"} if min_status == "reviewed" else {"reviewed", "ai-reviewed"}
            entries = [e for e in self.entries if e.status in allowed]
        return [e for e in entries if not languages or e.language in languages]

    @property
    def runnable(self) -> list[GoldenEntry]:
        """The entries ``--include-drafts`` runs: all but the rejected ones."""
        return [e for e in self.entries if e.status != "rejected"]

    def batch(self, number: int) -> list[GoldenEntry]:
        """Entries of review batch ``number`` (1-based, 20 per batch, in file order)."""
        start = (number - 1) * BATCH_SIZE
        return self.entries[start : start + BATCH_SIZE]


def load_golden(path: Path) -> GoldenSet:
    """Read and validate the golden set."""
    return GoldenSet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def words(text: str, language: Language) -> list[str]:
    """Folded words (search folding: diacritics, letter variants, case)."""
    return _WORD.findall(search_text(text, language))


def shared_runs(question: str, text: str, language: Language, n: int = LEAK_RUN) -> list[str]:
    """Runs of ``n`` consecutive words found in both ``question`` and ``text``."""
    asked = words(question, language)
    source = words(text, language)
    grams = {tuple(source[i : i + n]) for i in range(len(source) - n + 1)}
    found = [
        " ".join(asked[i : i + n])
        for i in range(len(asked) - n + 1)
        if tuple(asked[i : i + n]) in grams
    ]
    return list(dict.fromkeys(found))


def leakage(entry: GoldenEntry, articles: dict[str, Article]) -> list[str]:
    """Word runs the question shares with its expected articles (Arabic and French).

    ``articles`` is keyed by article ID (``code-du-travail:39``).
    """
    found: list[str] = []
    for number in entry.expected_articles:
        article = articles.get(number)
        if article is None:
            continue
        for language, text in ((Language.AR, article.text_ar), (Language.FR, article.text_fr)):
            if text:
                found += [
                    f"art. {number}: {run}" for run in shared_runs(entry.question, text, language)
                ]
    return found


def check_golden(golden: GoldenSet, articles: dict[str, Article]) -> dict[str, list[str]]:
    """Problems per entry id: leaked word runs and expected articles missing from the corpus."""
    problems: dict[str, list[str]] = {}
    for entry in golden.entries:
        issues = [f"leak: {run}" for run in leakage(entry, articles)]
        issues += [
            f"article {n} is not in the corpus"
            for n in entry.expected_articles
            if n not in articles
        ]
        if issues:
            problems[entry.id] = issues
    return problems


def render_entries(entries: Iterable[GoldenEntry], articles: dict[str, Article], title: str) -> str:
    """A readable Markdown review sheet: each question with its articles' opening lines."""
    entries = list(entries)
    counts: dict[str, int] = {}
    for e in entries:
        counts[e.type] = counts.get(e.type, 0) + 1
    by_language: dict[str, int] = {}
    for e in entries:
        by_language[e.language] = by_language.get(e.language, 0) + 1
    lines = [
        f"# {title}",
        "",
        f"{len(entries)} entries; by language: "
        + ", ".join(f"{k} {v}" for k, v in sorted(by_language.items()))
        + "; by type: "
        + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
        + ".",
        "",
        "To review: is the question something a worker, employer or HR person would ask? Do the",
        "expected articles answer it, and only they? Are the key facts right and complete? Then",
        "set `status: reviewed` (or tell me what to change).",
        "",
    ]
    for e in entries:
        leaks = leakage(e, articles)
        lines += [
            f"## {e.id} · {e.language} · {e.type} · {e.status}",
            "",
            f"**Question:** {e.question}",
            "",
            "**Expected articles:** "
            + (", ".join(e.expected_articles) or "none (no answer in the corpus)"),
            "",
        ]
        if e.key_facts:
            lines += ["**Key facts:**", "", *[f"- {f}" for f in e.key_facts], ""]
        if e.notes:
            lines += [f"**Notes:** {e.notes}", ""]
        lines += [f"**Leakage check (5-word runs):** {'; '.join(leaks) if leaks else 'none'}", ""]
        for number in e.expected_articles:
            article = articles.get(number)
            if article is None:
                lines += [f"> art. {number}: not in the corpus", ""]
                continue
            text = article.text_ar if e.language != "fr" else article.text_fr
            text = text or article.text_ar or ""
            excerpt = text if len(text) <= 400 else text[:400].rsplit(" ", 1)[0] + " …"
            lines += [f"> **art. {number}:** " + excerpt.replace("\n", " "), ""]
    return "\n".join(lines)
