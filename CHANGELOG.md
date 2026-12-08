# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-08

The LLM is the operator's choice: any OpenAI-compatible API, hosted or local, or Gemini,
set separately for the answers, the Darija rewriter and the judge. No provider is the
default. Faster answers: retrieval starts before the rewrite returns, and the page shows
the articles found while the answer is being written. Darija and Arabizi answers take a
median of 14.2 s end to end instead of 21.1 s ([report](docs/results/latency-gemini.md)).

### Added

- Provider-agnostic LLM settings: `LLM_PROVIDER` (`openai_compatible` or `gemini`; empty:
  extractive answers), `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TIMEOUT`,
  `LLM_RATE_LIMIT_WAIT` and `LLM_EXTRA_BODY`, with `REWRITER_*` and `JUDGE_*` overrides
  that default to the `LLM_*` values.
- `openai_compatible`: one client for `/chat/completions` with JSON output
  (`OPENAI_COMPATIBLE_JSON_MODE`: `json_object`, `json_schema` or `none`), tested against a
  fake local server. It works with OpenAI, Mistral, Groq, OpenRouter, Ollama, vLLM and LM
  Studio; the README lists example base URLs.
- The `llm` package: the adapters behind one interface, and the shared HTTP call.
- Citation enforcement rule 8: outside the quotes, a French answer may only use Latin
  letters and an Arabic answer Arabic letters (and quoted Latin names). Letters of another
  script (Thai, Cyrillic, CJK...) make the answer retried, then refused.
- `PARALLEL_RETRIEVAL` (on): the question as typed is searched while the rewrite is on its
  way.
- `SOURCES_FIRST` (on): `/ask/stream` sends the articles found before the answer, and the
  page shows them with "Vérification des citations…".
- `RERANK_CANDIDATES_AGREE` (off): fewer reranked candidates when BM25 and dense agree.
  This never happened on the golden set.
- `generation` time in each answer's `timings_ms`.

### Changed

- The page's privacy note names no company: the question goes "to the LLM provider chosen
  by the operator of this site".
- Rewrites no longer use thinking (`GEMINI_REWRITER_THINKING_BUDGET=0`): faster rewrites,
  with the same golden-set outcome within one question.
- Answer timeout 30 s → 15 s (`LLM_TIMEOUT`; the p99 of evaluated answer calls is 12 s).

### Deprecated

- `GEMINI_API_KEY`, `GEMINI_ANSWER_MODEL`, `GEMINI_ANSWER_TIMEOUT`,
  `GEMINI_ANSWER_THINKING_BUDGET`, `GEMINI_MODEL`, `GEMINI_TIMEOUT`,
  `GEMINI_RATE_LIMIT_WAIT`, `LLM_PROVIDER=auto`, `QUERY_REWRITER=gemini[+lexicon]`,
  `JUDGE_PROVIDER=groq|mistral`, `GROQ_API_KEY` and `MISTRAL_API_KEY`. They are still
  read, with a warning, and map to the new settings with the same models as before. Cached
  answers, rewrites and verdicts stay valid.

## [0.2.0] - 2026-12-07

Gemini writes the answers by default, in the CLI, the API and the web page, and every
answer still rests on checked verbatim quotes. Without the model (no key, quota, outage)
answers are extractive and say so.

### Added

- Answers written by Gemini (`GEMINI_ANSWER_MODEL`, default `gemini-3.5-flash-lite`) from
  the numbered excerpts, as the answer JSON enforced by a response schema, with the same
  citation enforcement, retry and refusals. Answers are cached in
  `data/cache/generations.jsonl`, so a repeated request spends no quota.
- `LLM_PROVIDER=auto` (the new default): Gemini when `GEMINI_API_KEY` is set, the
  extractive answerer otherwise; `mock` forces extractive answers (tests, CI, offline).
- Extractive fallback in the CLI, API and page: when Gemini gives no response (daily or
  per-minute quota, timeout, overload) or there is no key, the answer quotes the best
  excerpt and starts with a notice ("Réponse extractive : service de génération
  indisponible", in Arabic for Arabic answers). The API adds `extractive` and `notice` to
  each answer, and `llm_answers` and `answer_model` to `/ready`; a fallback answer given
  while Gemini is down is not kept in the answer cache. When serving, a timeout or a 503
  falls back at once instead of being retried. Evaluations keep no fallback.
- The page's privacy note covers every question when Gemini writes the answers.
- Answer prompt v2: paraphrase backed by verbatim quotes, where every rule, condition, number
  and exception must be in the paragraph's own quotes; statements on an outdated French text
  rest on the Arabic text; at most 4 cited paragraphs; only the covered part of a question.
- Citation enforcement: every number a paragraph states (digits, French or Arabic words) must
  be stated by its quotes, an article number or a law number; otherwise the answer is retried.
- Refusal kind `unavailable` when the answer model gives no response (quota, timeout, outage).
- `mlrag eval` with `LLM_PROVIDER=gemini`: answers by the Gemini model, rows that keep the
  accepted answer and its generation time, `--id` to run a fixed subset, and a stop with exit
  code 3 (resumable) on a spent daily quota, a refused model or key, or no response. A
  timeout is retried once; a daily limit is told apart from a per-minute rate limit.
- Eval reports: a three-way outcome per answerable question (correct answer citing an expected
  article, wrong answer citing none, refused); the wrong-answer count is in the README table.
- Answer judge prompt v3 (unquoted article context that sets who, when, scope or a
  condition is unsupported) and `mlrag judge-agreement` (agreement and Cohen's kappa against
  labels). AI-labeled calibration on 39 answers: completeness 38/39, kappa 0.95;
  faithfulness 35/39, kappa 0.54, under the 0.6 gate, so not calibrated.
- `mlrag judge`: an LLM judge (`JUDGE_PROVIDER` groq or mistral; default Groq
  `openai/gpt-oss-120b`, paced under its per-minute request and token limits; cached in
  `JUDGE_CACHE`) for saved
  answers: faithfulness of each paragraph to its own quotes, golden key-fact coverage,
  language and computed amounts. `mlrag judge-calibration` exports a blind CSV of judged
  answers for human labels, with the system and verdict in a separate key file.

### Fixed

- The extractive answerer cut a long sentence at 40 words, even mid-clause (article 231:
  "… chez le même employeur, à"). A sentence announcing a list is now quoted with its
  list; any other long sentence is cut after its last whole clause.
- An article retrieved only in the other language (its French text for an Arabic or Darija
  question, or the reverse) now reaches the answer model with its answer-language text too,
  for up to 2 articles, after the retrieved excerpts. MockLLM answers are unchanged on the
  sample questions; on new non-golden questions (`data/eval/samples_counterparts.yaml`)
  Gemini answered one more of them, from the added Arabic text.

- A quote extended through a list no longer breaks the Markdown blockquote ("-" and "1."
  markers escaped), and a quote contained in another one of the same text is shown once.
- `--verbose` shows the rewrite that was searched (and the lexicon rewrite apart when it was
  not), matching the "understood as" line.
- French refusal text: "relever du droit pénal" (de + le / les contracted).
- Number check: "واحد/واحدة" counts as 1 only in a compound ("مرة واحدة" is "once"), and an
  Arabic dual in a quote ("بمحاولتين") backs the number 2.
- A rerun from the answer cache reports each answer at the time of its original call, not
  the time of the cache lookup.

### Changed

- The page and the docs no longer describe a demo or extractive-only answers; the banner
  says what is checked. README results put Gemini first, with the extractive fallback for
  comparison, and screenshots of real answers replace the old GIF.
- The Gemini HTTP call and the JSONL response cache are shared by the query rewriter and the
  answer generator (no change in rewriter behaviour or cache format).

### Removed

- Answer prompt v3 (`ANSWER_PROMPT`): not validated, and it refused a question v2
  answers. Rewrite prompt v2 (`REWRITE_PROMPT`): lower MRR than v1. Both settings are
  gone; their history is in `docs/EVAL_LOG.md`.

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

[Unreleased]: https://github.com/0khacha/morocco-legal-rag/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/0khacha/morocco-legal-rag/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/0khacha/morocco-legal-rag/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/0khacha/morocco-legal-rag/releases/tag/v0.1.0
