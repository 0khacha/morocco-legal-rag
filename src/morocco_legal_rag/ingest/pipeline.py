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
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from morocco_legal_rag.ingest.align import align_articles
from morocco_legal_rag.ingest.articles import parse_articles
from morocco_legal_rag.ingest.pdf import PageText, extract_pages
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


def sha256_of(path: Path) -> str:
    """SHA-256 of a file, as lowercase hex."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ingest_law(law_id: str, entries: list[ManifestEntry], raw_dir: Path) -> LawIngest:
    """Extract, split and align every language version of one law.

    Args:
        law_id: The law to ingest.
        entries: Manifest entries for that law (one per language).
        raw_dir: Directory the entries' ``file`` paths are relative to.

    Returns:
        The extracted pages and the aligned articles.

    Raises:
        ChecksumMismatchError: If a raw file differs from the manifest checksum.
    """
    pages: dict[Language, list[PageText]] = {}
    parsed: dict[Language, list[ParsedArticle]] = {}
    for entry in entries:
        path = raw_dir / entry.file
        actual = sha256_of(path)
        if actual != entry.sha256:
            msg = f"{path}: SHA-256 {actual} does not match the manifest ({entry.sha256})"
            raise ChecksumMismatchError(msg)
        log.info("extracting %s (%s)", path, entry.language)
        pages[entry.language] = extract_pages(path, entry.language)
        parsed[entry.language] = parse_articles(pages[entry.language], law_id, entry.language)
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
    )
    flagged = sum(a.fr_version_mismatch for a in articles)
    log.info(
        "%s: %d articles aligned, %d flagged fr_version_mismatch", law_id, len(articles), flagged
    )
    return LawIngest(law_id, pages, articles)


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
    return out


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
        "# Phase 2 check: parsed articles",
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
