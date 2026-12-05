"""Ingestion of one law: manifest entries → pages → articles → aligned AR/FR articles.

Outputs, under ``data/processed/<law_id>/``:

* ``articles.jsonl``: one :class:`~morocco_legal_rag.schemas.Article` per line.
* ``pages_<lang>.jsonl``: the extracted text of every page, with footnotes and OCR flag.

:func:`write_preview` renders chosen articles to a UTF-8 Markdown file for human review
(Arabic in ``dir="rtl"`` blocks, with the first code points listed so the storage order can
be checked independently of how a terminal or editor displays it).
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from morocco_legal_rag.ingest.align import align_articles, this_law_filter
from morocco_legal_rag.ingest.articles import parse_articles
from morocco_legal_rag.ingest.checks import isolated_arabic_letters
from morocco_legal_rag.ingest.pdf import PageText, extract_pages
from morocco_legal_rag.ingest.profile import DEFAULT_PROFILE, ParseProfile
from morocco_legal_rag.schemas import Article, Language, ManifestEntry, ParsedArticle

log = logging.getLogger(__name__)

PREVIEW_CODEPOINTS = 12


class ChecksumMismatchError(RuntimeError):
    """A raw file does not match the SHA-256 recorded in the manifest."""


@dataclass(frozen=True)
class LawIngest:
    """Everything extracted for one law."""

    law_id: str
    pages: dict[Language, list[PageText]]
    articles: list[Article]
    rejected_headings: list[dict[str, object]] = field(default_factory=list)
    profile: ParseProfile = DEFAULT_PROFILE


def sha256_of(path: Path) -> str:
    """SHA-256 of a file, as lowercase hex."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest_law(
    law_id: str,
    entries: list[ManifestEntry],
    raw_dir: Path,
    profile: ParseProfile = DEFAULT_PROFILE,
) -> LawIngest:
    """Extract, split and align every language version of one law.

    Args:
        law_id: The law to ingest.
        entries: Manifest entries for that law (one per language).
        raw_dir: Directory the entries' ``file`` paths are relative to.
        profile: The law's parsing settings (``data/laws/<law_id>/parse.yaml``).

    Returns:
        The extracted pages and the aligned articles.

    Raises:
        ChecksumMismatchError: If a raw file differs from the manifest checksum.
    """
    pages: dict[Language, list[PageText]] = {}
    parsed: dict[Language, list[ParsedArticle]] = {}
    rejected: list[dict[str, object]] = []
    for entry in entries:
        path = raw_dir / entry.file
        actual = sha256_of(path)
        if actual != entry.sha256:
            msg = f"{path}: SHA-256 {actual} does not match the manifest ({entry.sha256})"
            raise ChecksumMismatchError(msg)
        log.info("extracting %s (%s)", path, entry.language)
        pages[entry.language] = extract_pages(path, entry.language)
        parsed[entry.language] = parse_articles(
            pages[entry.language], law_id, entry.language, profile, rejected
        )
        log.info("%s %s: %d articles", law_id, entry.language, len(parsed[entry.language]))

    fr_entry = next((e for e in entries if e.language is Language.FR), None)
    ar_entry = next((e for e in entries if e.language is Language.AR), None)
    fr_date = fr_entry.version_date if fr_entry else None
    articles = align_articles(
        parsed.get(Language.AR, []),
        parsed.get(Language.FR, []),
        ar_footnotes=[n.text for p in pages.get(Language.AR, []) for n in p.footnotes],
        fr_version_date=fr_date if isinstance(fr_date, date) else None,
        amendments=ar_entry.amending_texts if ar_entry else [],
        counts_as_amendment=(
            this_law_filter(profile.amendments.this_law)
            if profile.amendments.scope == "this_law"
            else None
        ),
    )
    flagged = sum(a.fr_version_mismatch for a in articles)
    log.info(
        "%s: %d articles aligned, %d flagged fr_version_mismatch", law_id, len(articles), flagged
    )
    if rejected:
        log.info("%s: %d heading candidates rejected (parse_report.json)", law_id, len(rejected))
    return LawIngest(law_id, pages, articles, rejected, profile)


def write_outputs(result: LawIngest, processed_dir: Path) -> Path:
    """Write ``articles.jsonl`` and ``pages_<lang>.jsonl`` for one law.

    Returns:
        The law's output directory.
    """
    out = processed_dir / result.law_id
    out.mkdir(parents=True, exist_ok=True)
    with (out / "articles.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        for article in result.articles:
            fh.write(article.model_dump_json() + "\n")
    for language, pages in result.pages.items():
        with (out / f"pages_{language}.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
            for page in pages:
                fh.write(json.dumps(asdict(page), ensure_ascii=False) + "\n")
    if result.profile != DEFAULT_PROFILE:
        write_parse_report(result, out / "parse_report.json")
    return out


def write_parse_report(result: LawIngest, path: Path) -> None:
    """The law's parse report: the profile used and every rejected heading candidate."""
    by_language: dict[str, int] = {}
    for article in result.articles:
        for language, text in (("ar", article.text_ar), ("fr", article.text_fr)):
            if text is not None:
                by_language[language] = by_language.get(language, 0) + 1
    report = {
        "law_id": result.law_id,
        "articles": len(result.articles),
        "articles_by_language": by_language,
        "with_related_ids": sum(bool(a.related_ids) for a in result.articles),
        "profile": result.profile.model_dump(),
        "rejected_headings": result.rejected_headings,
        "isolated_letters": [
            {"article": a.article_number, "letter": hit.letter, "context": hit.context}
            for a in result.articles
            for hit in isolated_arabic_letters(a.text_ar or "")
        ],
    }
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    path.with_suffix(".md").write_text(render_parse_report(report), encoding="utf-8", newline="\n")


def render_parse_report(report: dict[str, Any]) -> str:
    """The parse report as Markdown, one row per rejected heading candidate."""
    rejected: list[dict[str, Any]] = report["rejected_headings"]
    signals: dict[str, int] = {}
    for r in rejected:
        key = " + ".join(r["signals"])
        signals[key] = signals.get(key, 0) + 1
    by_language = ", ".join(f"{k} {v}" for k, v in report["articles_by_language"].items())
    lines = [
        f"# Parse report: {report['law_id']}",
        "",
        f"{report['articles']} articles ({by_language}); {report['with_related_ids']} with "
        f"related_ids. {len(rejected)} heading candidates rejected: "
        + (", ".join(f"{k} {v}" for k, v in sorted(signals.items())) or "none")
        + ".",
        "",
        "A candidate is rejected only when at least "
        f"{report['profile']['heading_rules']['reject_when']} signals agree (small type, "
        "off-center, number not rising); rejected lines are "
        + ("dropped" if report["profile"]["heading_rules"]["drop_rejected"] else "kept as text")
        + ".",
        "",
        f"Isolated Arabic letters (a letter split from its word?): "
        f"{len(report.get('isolated_letters', []))}"
        + "".join(
            f"\n- art. {h['article']}: `{h['context']}`" for h in report.get("isolated_letters", [])
        ),
        "",
        "| lang | page | line | after article | signals | size | x0-x1 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rejected:
        x0, x1 = r["extent"]
        lines.append(
            f"| {r['language']} | {r['page']} | {r['line']} | {r['after_article']} | "
            f"{', '.join(r['signals'])} | {r['size']} | {x0:.0f}-{x1:.0f} |"
        )
    return "\n".join(lines) + "\n"


def codepoints(text: str, count: int = PREVIEW_CODEPOINTS) -> str:
    """The first ``count`` code points of ``text`` as ``U+XXXX`` values."""
    return " ".join(f"U+{ord(c):04X}" for c in text[:count])


def write_preview(articles: list[Article], numbers: list[str], path: Path) -> None:
    """Render the given articles to a UTF-8 Markdown file for review.

    Args:
        articles: Aligned articles.
        numbers: Article numbers to include, in this order.
        path: Output file.

    Raises:
        KeyError: If an article number is not among ``articles``.
    """
    by_number = {a.article_number: a for a in articles}
    flagged = [a.article_number for a in articles if a.fr_version_mismatch]
    out = [
        "# Ingest preview: parsed articles",
        "",
        f"{len(articles)} articles aligned; {len(flagged)} flagged `fr_version_mismatch`: "
        + ", ".join(flagged),
        "",
        "Text is shown exactly as stored (logical Unicode order). The code points under each",
        "Arabic text are its first characters in storage order.",
        "",
    ]
    for number in numbers:
        out += _preview_article(by_number[number])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def _preview_article(a: Article) -> list[str]:
    lines = [f"## Article {a.article_number}", ""]
    lines.append(f"- fr_version_mismatch: `{str(a.fr_version_mismatch).lower()}`")
    lines += [f"  - {reason}" for reason in a.fr_mismatch_reasons]
    lines += [
        f"- pages: AR {_pages(a.pages_ar)}, FR {_pages(a.pages_fr)}; "
        f"ocr: AR `{str(a.ocr_ar).lower()}`, FR `{str(a.ocr_fr).lower()}`",
    ]
    if a.related_ids:
        lines.append(f"- related_ids: {', '.join(f'`{r}`' for r in a.related_ids)}")
    lines += [f"- note (AR): {n}" for n in a.notes_ar]
    lines += [f"- note (FR): {n}" for n in a.notes_fr]
    lines += [
        "",
        "### AR",
        "",
        '<div dir="rtl" lang="ar">',
        "",
        *[f"{i}. {h}" for i, h in enumerate(a.hierarchy_path_ar, start=1)],
        "",
        *_paragraphs(a.text_ar),
        "</div>",
        "",
        f"First code points: `{codepoints(a.text_ar or '')}`",
        "",
        "### FR",
        "",
        *[f"{i}. {h}" for i, h in enumerate(a.hierarchy_path_fr, start=1)],
        "",
        *_paragraphs(a.text_fr),
    ]
    return lines


def _pages(pages: tuple[int, int] | None) -> str:
    if pages is None:
        return "-"
    start, end = pages
    return str(start) if start == end else f"{start}-{end}"


def _paragraphs(text: str | None) -> list[str]:
    if not text:
        return ["_(no text)_", ""]
    out: list[str] = []
    for paragraph in text.splitlines():
        out += [paragraph, ""]
    return out
