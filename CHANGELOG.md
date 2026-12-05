# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-05

First public release: question answering over four Moroccan legal texts in French, Arabic,
Darija and Arabizi, with article-level citations and refusals.

### Added

- **Scaffold.** uv project, ruff, mypy (strict), pytest, pre-commit with detect-secrets,
  GitHub Actions CI on Linux and Windows, typed settings from the environment.
- **Ingestion.** Official AR and FR PDFs to articles: Arabic text rebuilt in logical
  order from glyph positions, Tesseract OCR fallback for pages without text, heading
  hierarchy, footnotes, AR/FR article pairing, a `fr_version_mismatch` flag for outdated
  French text, a source manifest with checksums and Bulletin Officiel references, and a
  parse profile per law; `mlrag fetch` downloads the sources and verifies their checksums.
- **Chunking.** Structure-aware chunks (one article, or split by alinéa), stable IDs,
  context headers, a BGE-M3 token cap and a chunking report.
- **Hybrid index.** BM25 per law and language with Arabic and French analyzers, BGE-M3
  dense vectors in Qdrant, reciprocal rank fusion, direct lookup of named articles,
  incremental re-indexing law by law.
- **Reranking.** bge-reranker-v2-m3 as int8 ONNX (deterministic, one pair at a time, about
  2.5 times faster than fp32), with each ranking's top chunks added to the pool.
- **Generation.** A provider interface, an extractive MockLLM, and citation enforcement:
  every paragraph quotes a retrieved article, quotes are matched on normalised text, one
  retry, then a refusal. Refusals below a rerank score threshold, a scope check for nearby
  domains that are not indexed, no computed amounts, a pointer to a lawyer or adoul for
  family matters.
- **Evaluation.** A 167-question golden set (20 human-reviewed, 131 AI-reviewed, 16 Arabizi
  drafts) and `mlrag eval`: Recall@5, MRR, refusal rates, citation accuracy, key-fact
  coverage, a threshold sweep, per-language and per-law breakdowns, cached candidates and
  resumable runs.
- **Corpus.** Code du travail, Code de la famille, law 09-08 (personal data) and decree
  2-09-165.
- **Darija and Arabizi.** A human-reviewed Darija-to-MSA lexicon (64 terms) with Arabizi
  spellings, and Gemini query rewriting into MSA and French, falling back to the lexicon.
- **API and demo.** FastAPI (`/ask`, `/ask/stream`, `/articles`, `/laws`, `/ready`) with a
  rate limit, a queue and an answer cache; a Streamlit page in French or Arabic (right to
  left) that opens each cited article in both languages.
- **Deployment.** A Docker image (API, page, or both in one container), docker compose,
  a `SPACE_MODE` preset for 2-CPU hosts, a latency probe, and guides for a Hugging Face
  Space and Oracle Cloud Always Free (ARM).

[Unreleased]: https://github.com/0khacha/morocco-legal-rag/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/0khacha/morocco-legal-rag/releases/tag/v0.1.0
