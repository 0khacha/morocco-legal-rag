"""Turn aligned articles into chunks: one per article and language, or several for long ones.

Chunk IDs have the form ``{law_id}:{lang}:art-{article}:p{part:02d}``, e.g.
``code-du-travail:ar:art-39:p01``; a suffixed article number becomes ``art-16-bis``. IDs
depend only on structure, so they are stable across runs; ``text_sha256`` tracks content.

``text`` is the exact printed span. ``embed_text`` is what gets embedded and BM25-indexed:

    <law title>
    <heading > heading > ...>
    <"المادة 39" / "Article 39">[ (part 2/3)][ — stale-French marker]
    [<list lead-in carried from an earlier part> …]

    <text>
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from morocco_legal_rag.chunking.split import (
    DEFAULT_WORD_BUDGET,
    Part,
    Size,
    split_aligned,
    split_article,
    word_count,
)
from morocco_legal_rag.ingest.normalize import search_text
from morocco_legal_rag.schemas import (
    TODO_VERIFY,
    Article,
    Chunk,
    ChunkMetadata,
    Language,
    ManifestEntry,
)

logger = logging.getLogger(__name__)

HISTOGRAM_BINS: tuple[int, ...] = (50, 100, 150, 200, 250)
"""Upper bounds (inclusive) of the word-count histogram bins; the last bin is open."""

TOKEN_BINS: tuple[int, ...] = (128, 256, 384, 512)
"""Upper bounds (inclusive) of the token-count histogram bins; the last bin is open."""

DEFAULT_TOKEN_CAP = 512
_TOKEN_MARGIN = 8  # headroom for special tokens and the join between header and text

_AR_SUFFIX = {"bis": "مكررة", "ter": "ثالثة", "quater": "رابعة"}


@dataclass
class ChunkReport:
    """Summary of one law's chunking, written as ``chunk_report.json``."""

    law_id: str
    word_budget: int
    articles: int = 0
    chunks: dict[str, int] = field(default_factory=dict)
    split_articles: dict[str, list[str]] = field(default_factory=dict)
    paragraph_count_differs: list[str] = field(default_factory=list)
    independently_split: list[str] = field(default_factory=list)
    empty: dict[str, list[str]] = field(default_factory=dict)
    fr_version_mismatch: list[str] = field(default_factory=list)
    word_histogram: dict[str, dict[str, int]] = field(default_factory=dict)
    max_words: dict[str, int] = field(default_factory=dict)
    token_cap: int | None = None
    token_histogram: dict[str, dict[str, int]] = field(default_factory=dict)
    max_tokens: dict[str, int] = field(default_factory=dict)
    resplit_for_tokens: list[str] = field(default_factory=list)


def chunk_id(law_id: str, language: Language, article_number: str, part: int) -> str:
    """The chunk ID of one part of one article in one language."""
    article = article_number.replace(" ", "-")
    return f"{law_id}:{language.value}:art-{article}:p{part:02d}"


def article_label(article_number: str, language: Language) -> str:
    """The article number written as the language writes it: "المادة 39", "Article 16 bis".

    ``article_number`` is canonical ("16-bis", "2-12"): a suffix is written as a word, a
    sub-number keeps its hyphen.
    """
    number, suffix = article_number, ""
    head, _, last = article_number.rpartition("-")
    if head and last in _AR_SUFFIX:
        number, suffix = head, last
    if language is Language.FR:
        return " ".join(p for p in ("Article", number, suffix) if p)
    return " ".join(p for p in ("المادة", number, _AR_SUFFIX.get(suffix, suffix)) if p)


def histogram_label(count: int, bins: tuple[int, ...] = HISTOGRAM_BINS) -> str:
    """The histogram bin of a count, e.g. "51-100" or ">250"."""
    lower = 0
    for upper in bins:
        if count <= upper:
            return f"{lower}-{upper}"
        lower = upper + 1
    return f">{bins[-1]}"


def histogram(counts: list[int], bins: tuple[int, ...]) -> dict[str, int]:
    """Counts per bin, with every bin listed in order, even when empty."""
    found = Counter(histogram_label(c, bins) for c in counts)
    labels = [histogram_label(b, bins) for b in bins] + [f">{bins[-1]}"]
    return {label: found.get(label, 0) for label in labels}


def build_chunks(
    articles: list[Article],
    entries: list[ManifestEntry],
    *,
    budget: int = DEFAULT_WORD_BUDGET,
    token_counter: Size | None = None,
    token_cap: int = DEFAULT_TOKEN_CAP,
) -> tuple[list[Chunk], ChunkReport]:
    """Chunk one law's aligned articles.

    Args:
        articles: The law's articles, as written to ``articles.jsonl``.
        entries: The law's manifest entries (one per language).
        budget: Maximum words per chunk text.
        token_counter: Counts model tokens (BGE-M3). When given, an article with a chunk
            whose ``embed_text`` is over ``token_cap`` tokens is re-split by tokens; other
            articles keep their word-based split points.
        token_cap: Maximum tokens per ``embed_text``.

    Returns:
        The chunks (Arabic then French within each article, in article order) and a report.

    Raises:
        ValueError: If ``articles`` mix laws or a language has text but no manifest entry.
    """
    by_language = {e.language: e for e in entries}
    law_ids = {a.law_id for a in articles} | {e.law_id for e in entries}
    if len(law_ids) > 1:
        msg = f"articles and entries must belong to one law, got {sorted(law_ids)}"
        raise ValueError(msg)
    law_id = law_ids.pop() if law_ids else ""
    report = ChunkReport(law_id=law_id, word_budget=budget, articles=len(articles))
    if token_counter is not None:
        report.token_cap = token_cap
    titles = {
        Language.AR: next((e.title_ar for e in entries if e.title_ar), None),
        Language.FR: next((e.title_fr for e in entries if e.title_fr), None),
    }

    chunks: list[Chunk] = []
    for article in articles:
        texts = {
            Language.AR: article.text_ar or "",
            Language.FR: article.text_fr or "",
        }
        present = [lang for lang in Language if texts[lang].strip()]
        for lang in Language:
            if lang not in present:
                report.empty.setdefault(lang.value, []).append(article.article_number)
            elif lang not in by_language:
                number = article.article_number
                msg = f"{law_id}: no manifest entry for {lang.value} text of art. {number}"
                raise ValueError(msg)
        if article.fr_version_mismatch:
            report.fr_version_mismatch.append(article.article_number)

        context = _Context(article, texts, by_language, titles, law_id)
        split = _split(texts, present, budget, None)
        article_chunks = context.chunks(split)
        if token_counter is not None:
            sizes = [token_counter(c.embed_text) for c in article_chunks]
            if max(sizes, default=0) > token_cap:
                header = max(
                    n - token_counter(c.text) for n, c in zip(sizes, article_chunks, strict=True)
                )
                split = _split(texts, present, token_cap - header - _TOKEN_MARGIN, token_counter)
                article_chunks = context.chunks(split)
                report.resplit_for_tokens.append(article.article_number)
        if split.paragraph_count_differs:
            report.paragraph_count_differs.append(article.article_number)
        if split.independently_split:
            report.independently_split.append(article.article_number)
        for lang, lang_parts in split.parts.items():
            if len(lang_parts) > 1:
                report.split_articles.setdefault(lang.value, []).append(article.article_number)
        chunks += article_chunks

    _fill_counts(report, chunks, token_counter)
    return chunks, report


@dataclass(frozen=True)
class _Split:
    parts: dict[Language, list[Part]]
    aligned: bool
    paragraph_count_differs: bool = False
    independently_split: bool = False


@dataclass(frozen=True)
class _Context:
    article: Article
    texts: dict[Language, str]
    by_language: dict[Language, ManifestEntry]
    titles: dict[Language, str | None]
    law_id: str

    def chunks(self, split: _Split) -> list[Chunk]:
        number = self.article.article_number
        ids = {
            lang: [chunk_id(self.law_id, lang, number, i + 1) for i in range(len(p))]
            for lang, p in split.parts.items()
        }
        result = []
        for lang, lang_parts in split.parts.items():
            other = Language.FR if lang is Language.AR else Language.AR
            for index, part in enumerate(lang_parts):
                result.append(
                    _chunk(
                        article=self.article,
                        language=lang,
                        text=self.texts[lang],
                        part=part,
                        index=index,
                        part_count=len(lang_parts),
                        entry=self.by_language[lang],
                        title=self.titles[lang] or self.titles[other] or self.law_id,
                        chunk_ids=ids[lang],
                        counterpart_ids=ids.get(other, []),
                        aligned=split.aligned,
                    )
                )
        return result


def _split(
    texts: dict[Language, str], present: list[Language], budget: int, size: Size | None
) -> _Split:
    """Split each present language; at the same paragraphs when both have equal paragraphs."""
    if len(present) == len(Language):
        ar, fr = texts[Language.AR], texts[Language.FR]
        differs = len(ar.split("\n")) != len(fr.split("\n"))
        both = split_aligned(ar, fr, budget, size)
        if both is not None:
            return _Split({Language.AR: both[0], Language.FR: both[1]}, True, differs)
        parts = {lang: split_article(texts[lang], budget, size) for lang in present}
        return _Split(parts, False, differs, any(len(p) > 1 for p in parts.values()))
    return _Split({lang: split_article(texts[lang], budget, size) for lang in present}, False)


def _chunk(
    *,
    article: Article,
    language: Language,
    text: str,
    part: Part,
    index: int,
    part_count: int,
    entry: ManifestEntry,
    title: str,
    chunk_ids: list[str],
    counterpart_ids: list[str],
    aligned: bool,
) -> Chunk:
    body = text[part.start : part.end]
    is_ar = language is Language.AR
    pages = article.paragraph_pages_ar if is_ar else article.paragraph_pages_fr
    span = article.pages_ar if is_ar else article.pages_fr
    if span is None:  # pragma: no cover - present texts always have pages
        msg = f"art. {article.article_number} ({language.value}) has text but no pages"
        raise ValueError(msg)
    page_start = pages[part.paragraph_start] if pages else span[0]
    # The last paragraph ends on the page where the next one starts, or at the article's end.
    page_end = pages[part.paragraph_end] if part.paragraph_end < len(pages) else span[1]
    version_date = entry.version_date or entry.publication_date
    metadata = ChunkMetadata(
        law_id=article.law_id,
        law_title_fr=entry.title_fr,
        law_title_ar=entry.title_ar,
        law_number=entry.law_number,
        article_number=article.article_number,
        hierarchy_path_ar=list(article.hierarchy_path_ar),
        hierarchy_path_fr=list(article.hierarchy_path_fr),
        language=language,
        version_date=version_date,
        bo_number=entry.bo_number,
        status=entry.status,
        source_url=entry.source_url,
        page_start=page_start,
        page_end=max(page_start, page_end),
        ocr=article.ocr_ar if is_ar else article.ocr_fr,
        fr_version_mismatch=article.fr_version_mismatch,
        related_ids=list(article.related_ids),
    )
    return Chunk(
        chunk_id=chunk_ids[index],
        part=index + 1,
        part_count=part_count,
        paragraph_start=part.paragraph_start,
        paragraph_end=part.paragraph_end,
        text=body,
        search_text=search_text(body, language),
        embed_text=_embed_text(
            body, language, title, article, index + 1, part_count, part.lead_in, version_date
        ),
        lead_in=part.lead_in,
        counterpart_ids=counterpart_ids,
        aligned_counterpart_id=counterpart_ids[index] if aligned and counterpart_ids else None,
        text_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
        metadata=metadata,
    )


def _embed_text(
    body: str,
    language: Language,
    title: str,
    article: Article,
    part: int,
    part_count: int,
    lead_in: str | None,
    version_date: date | str | None,
) -> str:
    is_ar = language is Language.AR
    hierarchy = article.hierarchy_path_ar if is_ar else article.hierarchy_path_fr
    label = article_label(article.article_number, language)
    if part_count > 1:
        label += f" (الجزء {part}/{part_count})" if is_ar else f" (partie {part}/{part_count})"
    if not is_ar and article.fr_version_mismatch:
        year = version_date.year if isinstance(version_date, date) else TODO_VERIFY
        label += f" [version {year}, may be outdated]"
    lines = [title, " > ".join(hierarchy), label]
    if lead_in:
        lines.append(f"{lead_in} …")
    return "\n".join(line for line in lines if line) + "\n\n" + body


def _fill_counts(report: ChunkReport, chunks: list[Chunk], token_counter: Size | None) -> None:
    for lang in Language:
        own = [c for c in chunks if c.metadata.language is lang]
        words = [word_count(c.text) for c in own]
        report.chunks[lang.value] = len(own)
        report.max_words[lang.value] = max(words, default=0)
        report.word_histogram[lang.value] = histogram(words, HISTOGRAM_BINS)
        logger.info(
            "%s %s: %d chunks, words per chunk %s",
            report.law_id,
            lang.value,
            len(own),
            ", ".join(f"{k}: {v}" for k, v in report.word_histogram[lang.value].items()),
        )
        if token_counter is None:
            continue
        tokens = [token_counter(c.embed_text) for c in own]
        report.max_tokens[lang.value] = max(tokens, default=0)
        report.token_histogram[lang.value] = histogram(tokens, TOKEN_BINS)
        logger.info(
            "%s %s: tokens per embed_text %s",
            report.law_id,
            lang.value,
            ", ".join(f"{k}: {v}" for k, v in report.token_histogram[lang.value].items()),
        )


def read_articles(path: Path) -> list[Article]:
    """Load ``articles.jsonl``."""
    with path.open(encoding="utf-8") as handle:
        return [Article.model_validate_json(line) for line in handle if line.strip()]


def write_chunks(chunks: list[Chunk], report: ChunkReport, out_dir: Path) -> Path:
    """Write ``chunks.jsonl`` and ``chunk_report.json`` to ``out_dir``; return the JSONL path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "chunks.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for chunk in chunks:
            handle.write(chunk.model_dump_json() + "\n")
    (out_dir / "chunk_report.json").write_text(
        json.dumps(asdict(report), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


def write_chunk_preview(chunks: list[Chunk], numbers: list[str], path: Path) -> None:
    """Render the chunks of the given articles to a UTF-8 Markdown file, for review."""
    lines = ["# Chunk preview", ""]
    for number in numbers:
        selected = [c for c in chunks if c.metadata.article_number == number]
        lines += [f"## Article {number}", ""]
        if not selected:
            lines += ["(no chunks)", ""]
        for chunk in selected:
            meta = chunk.metadata
            counterparts = ", ".join(f"`{c}`" for c in chunk.counterpart_ids) or "none"
            lines += [
                f"### `{chunk.chunk_id}`",
                "",
                f"- part {chunk.part}/{chunk.part_count}, paragraphs "
                f"{chunk.paragraph_start}-{chunk.paragraph_end - 1}, "
                f"pages {meta.page_start}-{meta.page_end}, {word_count(chunk.text)} words",
                f"- aligned counterpart: `{chunk.aligned_counterpart_id}`",
                f"- counterparts: {counterparts}",
                f"- fr_version_mismatch: {meta.fr_version_mismatch}",
                f"- lead_in: {chunk.lead_in or 'none'}",
                "",
                "embed_text (header, then the exact text):",
                "",
            ]
            body = chunk.embed_text.replace("\n", "  \n")
            if meta.language is Language.AR:
                body = f'<div dir="rtl" lang="ar">\n\n{body}\n\n</div>'
            lines += [body, ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def read_chunks(path: Path) -> list[Chunk]:
    """Load ``chunks.jsonl``."""
    with path.open(encoding="utf-8") as handle:
        return [Chunk.model_validate_json(line) for line in handle if line.strip()]
