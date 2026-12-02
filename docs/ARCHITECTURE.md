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
| `ingest` | PDF → text, OCR fallback for scanned Arabic, cleaning, normalisation | 2 |
| `chunking` | Structure-aware chunks with hierarchy metadata | 3 |
| `index`, `retrieve` | Hybrid index, RRF fusion, cross-encoder reranking | 4 |
| `generate` | LLM provider interface (`MockLLM`, later `GeminiLLM`), prompts, citation enforcement | 5, 9 |
| `lang` | Language detection, Darija → MSA/FR query rewriting | 7 |
| `api` | FastAPI `/ask`, `/search`, `/health` | 8 |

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
- **Commit hygiene:** a `commit-msg` hook rejects AI-attribution trailers.
