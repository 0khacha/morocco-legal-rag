# Architecture

## Pipeline

```
offline:  manifest + raw PDF ─▶ ingest ─▶ chunking ─▶ index (BM25 + dense, Qdrant)
                               text, OCR,  1 article
                               normalise   = 1 chunk

online:   question ─▶ lang ─▶ retrieve ─▶ generate ─▶ citation check ─▶ answer
                     detect,   RRF fusion,  LLM provider   every citation must
                     Darija    rerank       (Mock/Gemini)  match a retrieved chunk,
                     rewrite                               else regenerate/refuse
```

## Modules

| Module | Responsibility | Phase |
|---|---|---|
| `config` | Typed settings from env / `.env` | 1 |
| `schemas` | `ManifestEntry`, `Manifest`, `ChunkMetadata`, `LawStatus`, `Language` | 1 |
| `manifest` | Load and validate `data/manifest.yaml` | 1 |
| `utils.seed` | Seed every RNG in use | 1 |
| `cli` | One sub-command per task | 1 |
| `ingest.pdf` | Glyph-level PDF text (logical order for Arabic), footnotes, OCR fallback | 2 |
| `ingest.ocr` | Tesseract OCR for pages without a text layer | 2 |
| `ingest.normalize` | `clean_text` (stored text) and `search_text` (folded copy) | 2 |
| `ingest.articles` | Article split and Livre > Titre > Chapitre > Section hierarchy | 2 |
| `ingest.align` | AR/FR pairing and `fr_version_mismatch` | 2 |
| `ingest.pipeline` | Checksum check, outputs, review preview | 2 |
| `chunking.split` | Alinéa packing to a word budget, aligned AR/FR splits, list lead-ins | 3 |
| `chunking.build` | Chunk IDs, `embed_text` headers, metadata, chunking report | 3 |
| `article_ref` | Canonical article numbers; article references in queries (direct lookup) | 3 |
| `lang.script` | Query script (Arabic / Latin / mixed) for BM25 routing | 4 |
| `index.analyzers` | BM25 tokens: Arabic folding + light prefix strip; French accents, elisions, stopwords | 4 |
| `index.models` | `Embedder` / `Reranker` interfaces: BGE-M3, bge-reranker-v2-m3, and fakes for tests | 4 |
| `index.store` | Build and open the index (Qdrant + bm25s), index manifest and staleness check | 4 |
| `retrieve.search` | Lookup, BM25, dense, RRF, rerank, stale-French substitution, stage timings | 4 |
| `retrieve.smoke` | Retrieval smoke set, with and without the BM25 analyzers | 4 |
| `generate` | LLM provider interface (`MockLLM`, later `GeminiLLM`), prompts, citation enforcement | 5, 9 |
| `lang` (rest) | Language detection, Darija → MSA/FR query rewriting | 7 |
| `api` | FastAPI: `/ask`, `/articles`, `/laws`, `/queue`, `/health`, `/ready`; `/search` only with `DEBUG_SEARCH`; per-IP rate limit, one question at a time | 8 |
| `ui` | Streamlit demo page, a thin client of the API (FR/AR labels, right-to-left Arabic) | 8 |

## Design decisions

- **Vector store:** Qdrant in local (embedded) mode. No server is needed for development,
  and the same client works against a Qdrant server in Docker.
- **Unverified facts:** the `TODO:verify` sentinel is a valid value in the schemas, so
  unchecked data can be stored explicitly instead of being guessed. Every occurrence is
  listed in `VERIFY.md`.
- **Source allowlist:** `schemas.OFFICIAL_DOMAIN_SUFFIXES` rejects any source URL outside
  official domains. Adding a domain is an explicit, reviewed change.
- **Light core:** heavy ML dependencies are added in the phase that needs them, so they
  don't slow CI earlier.
- **Arabic text order:** the official Arabic PDFs store text out of reading order. Lines are
  rebuilt from glyph positions and stored in logical Unicode order (see `ingest/pdf.py`).
  Regression tests check code points, not rendered text.
- **Authoritative language:** Arabic. Each article keeps both versions and a
  `fr_version_mismatch` flag; generation (phase 5) must answer from the Arabic text for a
  flagged article and say that the French translation may be outdated.
- **Commit hygiene:** a `commit-msg` hook rejects AI-attribution trailers.
- **Quote `text`, index `embed_text`:** a chunk's `text` is the exact printed span, so a
  citation never includes generated context. The heading path, the article number in the
  chunk's language and the stale-French marker go in `embed_text`, which is embedded and
  BM25-indexed.
- **Named articles bypass semantic search:** a query that names an article ("المادة 39",
  "art. 16 bis") is resolved by article number through `article_ref` and the chunk IDs.
- **Retrieval stages:** direct article lookup, BM25 on the query's script only, dense on
  both languages, reciprocal rank fusion (k = 60), then the cross-encoder on the top 15
  fused candidates (256 tokens each; skipped when the query names an article). Each stage is timed (`mlrag search --verbose`). See `docs/RETRIEVAL.md`.
- **No model in CI:** retrieval code depends on `Embedder` / `Reranker` interfaces. CI and
  the default test run use a hashing embedder and a word-overlap reranker; tests with the
  real models are marked `slow`. The models need the `ml` extra (CPU-only PyTorch).
- **Generation behind a JSON contract:** the provider returns
  `{"refuse", "paragraphs": [{"text", "citations": [{"chunk_id", "quote"}]}]}`, and citation
  enforcement checks it before anything is shown: every paragraph cited, every chunk
  retrieved, every quote found in the cited text (normalised match, printed text displayed),
  stale French cited with its Arabic article. One retry, then refusal. See
  `docs/GENERATION.md`.
- **Darija on the query side only:** a reviewed lexicon rewrites Darija terms to MSA; the
  query is searched as typed and as rewritten. Answers to Darija questions are in simple MSA.
