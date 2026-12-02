# Data

## Source policy

- Only official sources: the Secrétariat Général du Gouvernement / Bulletin Officiel,
  the Ministry of Justice portal, and the official sites of the relevant ministries.
  The code enforces this through `OFFICIAL_DOMAIN_SUFFIXES` in `schemas.py`.
- The Arabic text is authoritative. French versions are translations.
- Prefer consolidated versions. When none exists, record the amending texts and flag it.
- Raw files live in `data/raw/` and are never committed. `data/manifest.yaml` records
  where each one came from, when it was downloaded, and its SHA-256.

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
samples/phase2_check.md` parses without writing outputs and renders the listed articles to a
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

## Chunk metadata (`ChunkMetadata`)

`law_id, law_title_fr, law_title_ar, law_number, article_number, hierarchy_path_ar,
hierarchy_path_fr, language, version_date, bo_number, status, source_url, page, ocr,
fr_version_mismatch`.

One article per chunk. Long articles are split by alinéa, and each part keeps its parent
headings in both hierarchy fields.

## OCR

Pages with no text layer (fewer than 20 visible characters) are OCR'd with Tesseract
(`ara` or `fra`). Pages with a text layer are never OCR'd. Every OCR'd page is logged,
flagged `ocr: true` in `pages_*.jsonl`, and propagates to `ocr_ar` / `ocr_fr` and the chunk
metadata. The two Code du travail PDFs need no OCR.

## Corpus

| Law | Status in corpus |
|---|---|
| Constitution (2011) | not yet ingested |
| Code de la famille | not yet ingested |
| Code du travail | AR (consolidated 2026-07-16) and FR (2011-10-26) ingested; see VERIFY.md |
| Dahir des Obligations et Contrats | not yet ingested |
| Protection des données personnelles | not yet ingested |

Law numbers and references go into the manifest only after they are checked against the
official source.
