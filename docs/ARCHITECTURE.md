# Architecture

## Pipeline

```
offline:  manifest + raw PDF ─▶ ingest ─▶ chunking ─▶ index (BM25 + dense, Qdrant)
                               text, OCR,  1 article
                               normalise   = 1 chunk

online:   question ─▶ lang ─▶ retrieve ─▶ generate ─▶ citation check ─▶ answer
                     detect,   RRF fusion,  LLM provider   every citation must
                     Darija    rerank       (configured)   match a retrieved chunk,
                     rewrite                               else regenerate/refuse
```

## Modules

| Module | Responsibility |
|---|---|
| `config`, `log`, `utils` | Typed settings from env / `.env` (and the `SPACE_MODE` preset), logging, seeding, CPU count, peak memory |
| `schemas`, `manifest` | `ManifestEntry`, `ChunkMetadata` and friends; load and validate `data/manifest.yaml` |
| `cli` | The `mlrag` commands, one per task |
| `ingest.pdf`, `ingest.ocr` | Glyph-level PDF text (logical order for Arabic), footnotes; Tesseract for pages without text |
| `ingest.normalize` | `clean_text` (stored text) and `search_text` (folded copy) |
| `ingest.articles`, `ingest.profile` | Article split and Livre > Titre > Chapitre > Section hierarchy, with a parse profile per law |
| `ingest.align` | AR/FR pairing and `fr_version_mismatch` |
| `ingest.checks`, `ingest.pipeline` | Checksum check, corpus checks (parse report), outputs, review preview |
| `chunking.split`, `chunking.build` | Alinéa packing to a word budget, aligned AR/FR splits; chunk IDs, `embed_text` headers, report |
| `article_ref` | Canonical article numbers; article references in queries (direct lookup) |
| `lang.script` | Query script (Arabic / Latin / mixed) for BM25 routing |
| `lang.darija`, `lang.arabizi`, `lang.lexicon_review` | Darija detection and lexicon rewriting to MSA, Arabizi spellings, lexicon review sheets |
| `index.analyzers` | BM25 tokens: Arabic folding + light prefix strip; French accents, elisions, stopwords |
| `index.models` | `Embedder` / `Reranker` interfaces: BGE-M3, bge-reranker-v2-m3 (int8 ONNX or fp32), fakes for tests |
| `index.store` | Build, update (law by law) and open the index (Qdrant + bm25s); staleness check |
| `retrieve.search` | Lookup, BM25, dense, RRF, rerank, stale-French substitution, stage timings |
| `retrieve.laws` | Which law a query names; the law of an ambiguous article number |
| `retrieve.rewrite`, `retrieve.llm_rewrite` | Query rewriting: lexicon, or the configured LLM with the lexicon as fallback |
| `retrieve.cache`, `retrieve.smoke` | Candidate cache for evaluation runs; retrieval smoke set |
| `llm` | Provider adapters behind one interface: OpenAI-compatible `/chat/completions`, Gemini; the shared HTTP call and its errors |
| `generate` | Prompt, the LLM answer model (`ChatLLM`) and the extractive fallback, quote matching, citation enforcement, scope check, answers |
| `evaluation` | Golden set and checks, `mlrag eval` harness, rewrite checks, review checklist |
| `api` | FastAPI: `/ask`, `/ask/stream`, `/articles`, `/laws`, `/queue`, `/health`, `/ready` (`/search` only with `DEBUG_SEARCH`); rate limit, one question at a time, latency probe |
| `ui` | Streamlit web page, a thin client of the API (FR/AR labels, right-to-left Arabic) |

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
  `fr_version_mismatch` flag; generation must answer from the Arabic text for a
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
