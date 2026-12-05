# Data

## Source policy

- Only official sources: the Secrétariat Général du Gouvernement / Bulletin Officiel,
  the Ministry of Justice portal, and the official sites of the relevant ministries.
  The code enforces this through `OFFICIAL_DOMAIN_SUFFIXES` in `schemas.py`.
- The Arabic text is authoritative. French versions are translations.
- Prefer consolidated versions. When none exists, record the amending texts and flag it.
- Raw files live in `data/raw/` and are never committed. `data/manifest.yaml` records
  where each one came from, when it was downloaded, and its SHA-256. `mlrag fetch`
  downloads the missing ones (`--law` for one law), keeps a file only if its SHA-256
  matches, skips files already present, and retries transient errors with backoff.

## Manifest entry (`ManifestEntry`)

| Field | Type | Notes |
|---|---|---|
| `law_id` | kebab-case str | Shared by the AR and FR versions of the same law |
| `title_fr`, `title_ar` | str or null | At least one is required |
| `law_number` | str or `TODO:verify` | |
| `language` | `ar` or `fr` | |
| `file` | str | Relative to `data/raw/`, forward slashes |
| `source_url` | URL or `TODO:verify` | Official domain only |
| `downloaded_at` | date | |
| `publication_date` | date or `TODO:verify` | |
| `bo_number` | str or `TODO:verify` | Bulletin Officiel number |
| `amending_texts` | list of `AmendingText` | `law_number`, `dahir`, `bo_number`, `bo_date`, as printed in the document |
| `status` | `in_force`, `amended` or `repealed` | Status of the stored version: `amended` means amended since that version |
| `consolidated` | bool | |
| `version_date` | date, `TODO:verify` or null | Date a consolidated text says it is current to |
| `sha256` | 64 hex chars | Checksum of the raw file, checked before every ingest |

## Ingestion output (`data/processed/<law_id>/`)

`mlrag ingest` writes, for each law in the manifest:

- `articles.jsonl`: one `Article` per line, Arabic and French side by side.
- `pages_ar.jsonl`, `pages_fr.jsonl`: every page's lines, footnote markers, footnotes and
  OCR flag, for debugging and re-chunking.

`mlrag ingest --law code-du-travail --dry-run --preview 1,6,16,39 --preview-out
samples/ingest_preview.md` parses without writing outputs and renders the listed articles to a
UTF-8 Markdown file for review.

### Article (`Article`)

| Field | Notes |
|---|---|
| `law_id`, `article_number` | `article_number` is `"1"` for *Article premier* / المادة الأولى |
| `text_ar`, `text_fr` | Text as printed, in logical Unicode order. Only extraction artefacts are repaired (NFKC, bullets, spacing, re-flowed lines); tatweel and diacritics are kept |
| `search_text_ar`, `search_text_fr` | Folded copies for matching only. AR: tatweel and diacritics removed; أ إ آ ٱ → ا; ى → ي; ة → ه; Eastern Arabic digits → ASCII. FR: case-folded |
| `hierarchy_path_ar`, `hierarchy_path_fr` | Lists of headings, outermost first: Livre/الكتاب > Titre/القسم > Chapitre/الباب > Section/الفرع > Sous-section/القسم الفرعي |
| `pages_ar`, `pages_fr` | First and last PDF page |
| `notes_ar`, `notes_fr` | Footnotes whose marker is in the article (amendments, implementing decrees) |
| `ocr_ar`, `ocr_fr` | True if any page of the article was OCR'd |
| `fr_version_mismatch`, `fr_mismatch_reasons` | See below |

### Stale French text (`fr_version_mismatch`)

The Arabic text is authoritative and, for the Code du travail, consolidated to 16 July 2026.
The French one is consolidated only to 26 October 2011. An article is flagged when:

1. it exists in only one version; or
2. the versions differ in status: one is empty or has a note starting with its repeal
   ("Abrogé ...", "نسخ ..."), and the other is not (article 256); or
3. an Arabic amendment footnote (تم تغيير / تتميم / إحلال / نسخ ...) dated after the French
   `version_date` is attached to it, by marker or by naming it ("تم تغيير وتتميم المادة 32").
   The date comes from the note or from the amending law's `bo_date` in the manifest; an
   undatable amendment is flagged; or
4. it uses a multi-word term that such an amendment substituted throughout the law.

Every flag carries its reasons. Answers must use the Arabic text for flagged articles and
say that the French translation may be outdated. Detection depends on the Arabic footnotes;
see `docs/VERIFY.md`.

## Chunks (`data/processed/<law_id>/chunks.jsonl`)

`mlrag chunk` reads `articles.jsonl` and writes `chunks.jsonl` (one `Chunk` per line) and
`chunk_report.json`. `--preview 39,335 --preview-out samples/chunk_preview.md` renders the
chunks of the listed articles to a UTF-8 Markdown file for review.

### Rules

- One chunk per article and language. An empty text (French art. 256) gives no chunk.
- An article over the budget (`--budget`, default 250 words) is split by alinéa: consecutive
  paragraphs are packed up to the budget and a paragraph is never cut, unless it alone is
  over the budget (then at sentence ends, then by words).
- When the Arabic and French texts have the same number of paragraphs, both are split at
  the same paragraph boundaries: part *n* in Arabic is part *n* in French
  (`aligned_counterpart_id`). Otherwise each is split on its own and only linked at
  article level (`counterpart_ids`).
- Lists stay flat, as printed. A part that starts inside a list carries the list's
  introduction (`lead_in`, the paragraph ending in ":" before the list) in its
  `embed_text` only.

### Chunk ID

`{law_id}:{lang}:art-{article}:p{part:02d}`, e.g. `code-du-travail:ar:art-39:p01`. A
suffixed article becomes `art-16-bis`. IDs depend only on structure; `text_sha256` changes
when the text does. Article numbers use the canonical form of
`morocco_legal_rag.article_ref`: ASCII digits, an optional sub-number and an optional
`bis` / `ter` / `quater`, joined by hyphens ("39", "16-bis", "2-12", "2-12-bis"; "2.1" and
"16 مكرر" are read as "2-1" and "16-bis"). The same module parses article references in
queries ("article 39", "art. 16 bis", "المادة ٣٩", "الفصل 2-1") for direct lookup.
Wherever an article is named outside a chunk (golden and smoke sets, evaluation) it is
law-qualified: `{law_id}:{number}`, e.g. `code-du-travail:39`, because several laws have
an article 39.

### Text fields

| Field | Content |
|---|---|
| `text` | The exact printed span: `text` of the article, sliced. This is what gets quoted |
| `search_text` | Folded copy of `text` (see `search_text_*` above) |
| `embed_text` | Header + blank line + `text`; embedded and BM25-indexed, never quoted |

The header has the law title, the heading path (`" > "`-joined), the article number in the
chunk's language ("المادة 39" / "Article 39"), the part when split ("(الجزء 2/3)" /
"(partie 2/3)"), "[version 2011, may be outdated]" on French chunks of flagged articles, and
the carried `lead_in` followed by " …".

### Chunk metadata (`ChunkMetadata`)

`law_id, law_title_fr, law_title_ar, law_number, article_number, hierarchy_path_ar,
hierarchy_path_fr, language, version_date, bo_number, status, source_url, page_start,
page_end, ocr, fr_version_mismatch`. Both hierarchy lists are on every chunk. Version date,
status, BO number and URL come from the chunk's language entry in the manifest.
`fr_version_mismatch` is set on both languages' chunks of a flagged article. `page_end` is
the page where the next part starts (or the article's last page), so it may be one page
late.

### Chunking report (Code du travail, budget 250 words)

`chunk_report.json` lists every count below with the article numbers.

| | Arabic | French |
|---|---|---|
| Articles | 589 | 589 (1 empty: art. 256) |
| Chunks | 600 | 600 |
| Articles split | 8 (105, 335, 361, 375, 450, 462, 522, 586) | 9 (the same + 533) |
| Longest chunk (words) | 236 | 249 |
| Chunks of 0-50 / 51-100 / 101-150 / 151-200 / 201-250 words | 316 / 218 / 42 / 18 / 6 | 234 / 235 / 84 / 24 / 23 |

39 articles have a different number of paragraphs in Arabic and French, so they cannot be
split at the same boundaries. Only one of them is long enough to split: 533 (French only, 2
parts; the Arabic is one chunk). The other 38 are single chunks in both languages.

Word counts are whitespace words. `mlrag chunk --tokens` counts BGE-M3 tokens instead and
re-splits chunks over `TOKEN_CAP`.

## OCR

Pages with no text layer (fewer than 20 visible characters) are OCR'd with Tesseract
(`ara` or `fra`). Pages with a text layer are never OCR'd. Every OCR'd page is logged,
flagged `ocr: true` in `pages_*.jsonl`, and propagates to `ocr_ar` / `ocr_fr` and the chunk
metadata (`ocr`). The current corpus needs no OCR.

Installing Tesseract 5 with the Arabic (`ara`) and French (`fra`) data (only needed for
scanned pages; without it, such a page fails with a clear error and the OCR tests are
skipped):

- Debian/Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-ara tesseract-ocr-fra`
- macOS: `brew install tesseract tesseract-lang`
- Windows: the [UB Mannheim build](https://github.com/UB-Mannheim/tesseract/wiki), plus
  `ara.traineddata` and `fra.traineddata` from
  [tessdata](https://github.com/tesseract-ocr/tessdata) in its `tessdata` folder.

Check with `tesseract --list-langs`. If the binary is not on `PATH`, set `TESSERACT_CMD`.

## Corpus

| Law | Status in corpus |
|---|---|
| Code du travail | AR (consolidated 2026-07-16) and FR (2011-10-26) ingested; see VERIFY.md |
| Code de la famille | AR (2021-07-29) and FR (2016-02-04) ingested |
| Loi 09-08 (personal data) | AR and FR ingested |
| Décret 2-09-165 (application of law 09-08) | AR only |
| Dahir des Obligations et Contrats | not ingested ([open issue](../README.md#roadmap)) |
| Constitution (2011) | not ingested ([open issue](../README.md#roadmap)) |

The French versions are older than the Arabic ones; the Arabic text is authoritative, and
articles whose versions differ carry a `fr_version_mismatch` flag (see
[ARCHITECTURE.md](ARCHITECTURE.md)).

Law numbers and references go into the manifest only after they are checked against the
official source.
