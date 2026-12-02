"""Build the Code du travail fixture PDFs from the full official PDFs in data/raw/.

    uv run python tests/fixtures/make_fixtures.py

The fixtures keep only the pages holding the regression-test articles, the page after each
(where the next article starts) and the pages holding their Livre/Titre/Chapitre headings.
Pages are copied with their original text layer (no re-rendering), so the parser sees
exactly what it sees in the full PDFs. ``pages.json`` maps each fixture page to its page in
the source PDF.

The script refuses to write fixtures that parse differently from the full PDFs: every
target article must have the same text, hierarchy and notes in both.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pymupdf

from morocco_legal_rag.ingest.articles import parse_articles
from morocco_legal_rag.ingest.pdf import PageText, extract_pages
from morocco_legal_rag.ingest.pipeline import sha256_of
from morocco_legal_rag.manifest import load_manifest
from morocco_legal_rag.schemas import Language, ParsedArticle

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "code-du-travail"
LAW = "code-du-travail"
# Regression-test articles: 1, 6, 16, 39 and 517, plus 4 and 256 for fr_version_mismatch.
ARTICLES = ("1", "4", "6", "16", "39", "256", "335", "517")


def heading_pages(pages: list[PageText], article: ParsedArticle) -> set[int]:
    """Pages on which each heading of the article's hierarchy starts."""
    found: set[int] = set()
    for heading in article.hierarchy_path:
        candidates = [
            p.page
            for p in pages
            if p.page <= article.page_start
            and any(line and heading.startswith(line) for line in p.lines)
        ]
        if not candidates:
            sys.exit(f"heading not found: {heading!r}")
        found.add(max(candidates))
    return found


def build(language: Language, source: Path) -> list[int]:
    pages = extract_pages(source, language)
    articles = {a.article_number: a for a in parse_articles(pages, LAW, language)}
    keep: set[int] = set()
    for number in ARTICLES:
        a = articles[number]
        # page_end + 1 holds the next article's heading, which closes this one.
        last = min(a.page_end + 1, len(pages))
        keep |= set(range(a.page_start, last + 1)) | heading_pages(pages, a)
    selected = sorted(keep)

    target = OUT / f"{language}.pdf"
    src = pymupdf.Document(source)
    out = pymupdf.Document()
    for number in selected:
        out.insert_pdf(src, from_page=number - 1, to_page=number - 1)
    out.save(target, garbage=4, deflate=True)
    out.close()
    src.close()

    fixture = {
        a.article_number: a for a in parse_articles(extract_pages(target, language), LAW, language)
    }
    for number in ARTICLES:
        full, small = articles[number], fixture[number]
        if (full.text, full.hierarchy_path, full.notes) != (
            small.text,
            small.hierarchy_path,
            small.notes,
        ):
            sys.exit(f"{language} article {number} parses differently in the fixture")
    return selected


def main() -> None:
    manifest = load_manifest(REPO / "data" / "manifest.yaml")
    OUT.mkdir(parents=True, exist_ok=True)
    page_map: dict[str, list[int]] = {}
    for entry in manifest.documents:
        if entry.law_id != LAW:
            continue
        source = REPO / "data" / "raw" / entry.file
        if sha256_of(source) != entry.sha256:
            sys.exit(f"{source} does not match the manifest checksum")
        page_map[entry.language.value] = build(entry.language, source)
        size = (OUT / f"{entry.language}.pdf").stat().st_size
        print(f"{entry.language}: pages {page_map[entry.language.value]} ({size // 1024} KiB)")
    (OUT / "pages.json").write_text(
        json.dumps(page_map, indent=1) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
