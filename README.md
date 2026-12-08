# morocco-legal-rag

[![CI](https://github.com/0khacha/morocco-legal-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/0khacha/morocco-legal-rag/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

**Ask a question about Moroccan law in French, Arabic or Darija. Get a short answer in which
every statement rests on a verbatim, machine-checked quote of the official text, with the
article, its version date and the authoritative Arabic text, or an honest "not found".**

Four texts are indexed: the Code du travail, the Code de la famille, law 09-08 on personal
data and its decree 2-09-165.

| French | Arabic | Darija (Arabizi) |
|---|---|---|
| [![A French question on paid leave, answered from article 231 of the Code du travail](docs/screenshots/answer-fr.png)](docs/screenshots/answer-fr.png) | [![An Arabic question on when paid leave is due, answered from article 231](docs/screenshots/answer-ar.png)](docs/screenshots/answer-ar.png) | [![The Arabizi question "wach lpatron y9der yjrini bla sbab?", understood as an MSA question and answered from article 35](docs/screenshots/answer-darija.png)](docs/screenshots/answer-darija.png) |

Real answers from the web page, 7 December 2026 (answer model `gemini-3.5-flash-lite`). The Darija answer
starts with how the question was understood: "فهمت سؤالك هكذا: هل يمكن للمشغل فصل الأجير بدون
سبب؟".

## Features

- **Quote-backed answers.** An LLM writes a short answer from the retrieved articles; every
  paragraph must cite them, and every quote, number and cited article is checked against the
  printed text. An answer that fails is retried once, then refused with the nearest
  articles.
- **Honest refusals.** Low-confidence questions, questions about laws that are not indexed
  (with the list of what is), and questions the articles do not answer are refused.
- **Bilingual, Arabic first.** Official Arabic and French texts are paired article by
  article; the Arabic text is authoritative, and outdated French translations are flagged.
- **Darija and Arabizi.** Questions in Moroccan Arabic, in Arabic or Latin script, are
  rewritten into legal MSA and French by an LLM, with a human-reviewed lexicon as fallback.
- **Hybrid retrieval.** BM25 per law and language plus BGE-M3 dense vectors, fused, then
  reranked by bge-reranker-v2-m3 in int8 ONNX; named articles ("article 39") are looked up
  directly.
- **Your choice of LLM.** Any OpenAI-compatible API, hosted or local (Ollama, vLLM, LM
  Studio...), or Gemini; the answer, rewriter and judge models are set separately.
- **Keeps working without the model.** If the LLM is out of quota, slow or down (or none is
  configured), the answer is extractive (quoted as printed) and says so: "Réponse extractive :
  service de génération indisponible".
- **Built to serve.** FastAPI with streaming progress, per-IP rate limit, answer cache, a
  queue for one CPU-bound question at a time; a Streamlit page in French and Arabic
  (right to left); Docker Compose.
- **Measured.** A 167-question golden set and `mlrag eval`: recall, MRR, refusals, the
  three-way outcome of each question, per language and per law, with every report committed.

## Architecture

```mermaid
flowchart LR
    subgraph Offline
        A[Official PDFs<br/>AR + FR] --> B[Ingest<br/>text order, OCR,<br/>AR/FR pairing]
        B --> C[Chunk<br/>by article and alinéa]
        C --> D[(Hybrid index<br/>BM25 + BGE-M3 in Qdrant)]
    end
    subgraph Query
        Q[Question<br/>FR / AR / Darija] --> R[Darija rewrite<br/>LLM or lexicon]
        R --> S[Search<br/>BM25 + dense, RRF]
        D --> S
        S --> T[Rerank<br/>bge-reranker-v2-m3 int8]
        T --> U{Score and<br/>scope check}
        U -- below threshold --> X[Refusal]
        U -- ok --> G[Answer<br/>LLM, quote-backed]
        G -- no response --> F[Extractive answer<br/>with a notice]
        G --> V{Citation check}
        F --> V
        V -- quotes verified --> Y[Answer + sources]
        V -- fails twice --> X
    end
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/GENERATION.md](docs/GENERATION.md).
All documentation: [docs/](docs/README.md).

## Results

**Golden set:** 151 questions (124 answerable, 27 with no answer in the texts), checked
against their articles by an AI reviewer; a human checked a sample of 20, with 20/20
agreement ([review](docs/results/review_report.md)). Reports:
[Gemini answers](docs/results/eval-full-gemini-flash-lite.md),
[extractive answers](docs/results/eval-full-default.md),
[comparison](docs/results/compare-mock-gemini.md).

**Retrieval** (the same for every answer model):

| Measure | Overall (n=124) | French (n=56) | Arabic (n=56) | Darija (n=12) |
|---|---|---|---|---|
| Recall@5 (expected article in the top 5) | 89% (110/124) | 89% | 88% | 92% |
| MRR | 0.794 | 0.799 | 0.780 | 0.833 |

**Answers.** Each answerable question ends one of three ways: a correct answer (cites an
expected article), a **wrong answer** (answers, but cites no expected article: the costly
case for a legal tool), or a refusal.

| Answerable questions | Overall (n=124) | French (n=56) | Arabic (n=56) | Darija (n=12) |
|---|---|---|---|---|
| Correct answers, Gemini | **90 (73%)** | 37 | 42 | 11 |
| **Wrong answers**, Gemini | **6 (5%)** | 2 | 3 | 1 |
| Refused, Gemini | 28 (23%) | 17 | 11 | 0 |
| Wrong answers, extractive fallback | 27 (22%) | 10 | 13 | 4 |

| Other measures, Gemini | |
|---|---|
| Correct refusals (no-answer questions refused) | 27/27 |
| Citation accuracy (cited articles that are expected ones) | 98/123 (80%) |
| Key facts found in the quotes, all answerable questions (a lexical proxy) | 129/224 (58%) |
| Answers accepted on the first attempt | 101/106 (5 retried) |

Gemini (`gemini-3.5-flash-lite`, answer prompt v2) refuses when the retrieved articles do not
answer, where the extractive fallback quotes the best excerpt anyway: that is most of the
gap in wrong answers. The refusal threshold was tuned on these 27 no-answer questions; held
out, the score gate alone is expected to refuse 82-89% of new ones
([EVAL_LOG.md](docs/EVAL_LOG.md)). The Darija column uses the LLM rewriter (`gemini-2.5-flash`).

**Answer judge** (an LLM judge, `openai/gpt-oss-120b` on Groq, checks each paragraph
against its quotes and each golden key fact against the answer). Agreement with labels on 39
answers, **AI-labeled calibration** (the labels were written by an AI annotator, not a
person; [calibration](docs/results/judge-v3-agreement-calibration.md),
[confirmation](docs/results/judge-v3-agreement-confirm.md)):

| Label | Agreement | Cohen's kappa | |
|---|---|---|---|
| Completeness (every key fact stated) | 38/39 (97%) | 0.95 | calibrated (AI-labeled) |
| Faithfulness (every statement supported by its quotes) | 35/39 (89.7%) | 0.54 | **not calibrated**: below the 0.6 gate |

So the judge's completeness verdicts can be read as AI-calibrated; its faithfulness verdicts
cannot yet, and no faithfulness rate is claimed here. The known weakness: a paragraph can
restate an article's unquoted opening ("pour un CDI") around a quoted list item.

**Provisional, Darija and Arabizi:** 30 questions, 14 Darija (reviewed) and 16 Arabizi
(drafts, not yet reviewed). Too few for more than a direction.

| 26 answerable questions | Lexicon only | LLM rewrite, `gemini-2.5-flash` (default) |
|---|---|---|
| Recall@5, Darija / Arabizi | 50% / 71% | 92% / 100% |
| False refusals | 18/26 | 0/26 |

**Latency** (full `POST /ask/stream` round trip, development machine with 8 cores, cold
caches, 8 December 2026, a day Gemini was overloaded; median of 5 runs per question;
[report](docs/results/latency-gemini.md)):

| Questions | Median | p90 | Articles shown after |
|---|---|---|---|
| French and Arabic, answered by Gemini (n=10) | 9.7 s | 16.0 s | 3.7 s |
| French and Arabic, refused before the model (n=6) | 3.4 s | 3.5 s | |
| Darija and Arabizi, answered by Gemini (n=7) | 14.2 s | 15.2 s | 9.9 s |

The page shows the articles found as soon as reranking ends, while the answer is being
written. Retrieval and reranking take about 2-4 s for French and Arabic and 9-12 s for Darija
(the rewrite, which now adds 0.8 s because the question is searched while it is on its way,
and two reranking passes); the rest is the answer call, a median of 5.9 s on the day measured
(4.0 s during the evaluation). Darija answers went from 21.1 s (v0.2.0) to 14.2 s. The API
needs about 2 GiB of memory ([docs/DEPLOY.md](docs/DEPLOY.md)).

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12) and, for Docker,
Docker Compose. The source PDFs are not in the repository: `mlrag fetch` downloads them from
the official URLs in [`data/manifest.yaml`](data/manifest.yaml) and checks their SHA-256.

```bash
git clone https://github.com/0khacha/morocco-legal-rag && cd morocco-legal-rag
cp .env.example .env        # then choose an LLM (LLM_PROVIDER, LLM_MODEL...; see below)
uv sync --frozen --extra ml --extra onnx --extra api --extra ui
uv run mlrag fetch          # the official PDFs into data/raw/, checksums verified
uv run mlrag ingest && uv run mlrag chunk && uv run mlrag index   # builds data/index, data/qdrant

uv run mlrag ask "Combien de jours de congé annuel payé par mois de service ?"
uv run mlrag serve          # API on http://127.0.0.1:8010 (docs at /docs)
uv run mlrag ui             # web page on http://127.0.0.1:8510

# or with Docker Compose (mounts ./data, reads the LLM settings from .env)
docker compose up --build   # API on :8010, page on :8510
```

Without an LLM configured everything still runs: answers are extractive, with the notice, and
Darija is rewritten by the reviewed lexicon. Development: `uv sync`, then `make check` (see
[CONTRIBUTING.md](CONTRIBUTING.md)); tests use fake models and need neither the PDFs nor a
key.

## Configuration

Settings come from the environment or `.env`; every one is listed with its default in
[`.env.example`](.env.example). The main ones:

| Variable | Default | What it does |
|---|---|---|
| `LLM_PROVIDER` | (empty) | `openai_compatible`, `gemini`, or `mock`; empty: no LLM, extractive answers and the lexicon |
| `LLM_BASE_URL` | (empty) | API root of an `openai_compatible` provider (`/chat/completions` is added) |
| `LLM_MODEL` | (empty) | Model that writes the answers, as the provider names it |
| `LLM_API_KEY` | (empty) | Its key (local servers may need none); sent in a header, never logged |
| `LLM_TIMEOUT` | `15` | Seconds per answer call before the extractive fallback |
| `REWRITER_*`, `JUDGE_*` | the `LLM_*` values | Another provider, URL, model or key for the Darija rewriter and the answer judge |
| `QUERY_REWRITER` | `auto` | `auto` (the LLM when one is configured, else the lexicon), `mock`, `llm`, `llm+lexicon`, `off` |
| `REFUSAL_THRESHOLD` | `0.05` | Top rerank score under which a question is refused |
| `TOP_K` | `5` | Articles kept after reranking |
| `RERANKER_BACKEND` | `onnx-int8` | `onnx-int8`, `fp32` (PyTorch) or `onnx-hub` |
| `SPACE_MODE` | `false` | Fewer reranked chunks, for a slow 2-CPU host |
| `ANSWER_CACHE_SIZE` | `256` | Repeated questions answered from memory (0: off) |
| `GENERATION_CACHE` | `data/cache/generations.jsonl` | LLM answers kept on disk (no quota spent twice) |
| `RATE_LIMIT_PER_MINUTE` | `10` | Questions per minute per client IP |
| `MAX_QUESTION_CHARS` | `1000` | Longest question accepted |
| `API_PORT`, `UI_PORT` | `8010`, `8510` | Host ports of the API and the page |

**Choosing the LLM.** No provider is the default. `openai_compatible` speaks the
`/chat/completions` API with JSON output; examples of base URLs:

| Provider | `LLM_PROVIDER` | `LLM_BASE_URL` (example) |
|---|---|---|
| OpenAI | `openai_compatible` | `https://api.openai.com/v1` |
| Mistral | `openai_compatible` | `https://api.mistral.ai/v1` |
| Groq | `openai_compatible` | `https://api.groq.com/openai/v1` |
| OpenRouter | `openai_compatible` | `https://openrouter.ai/api/v1` |
| Ollama (local) | `openai_compatible` | `http://localhost:11434/v1` |
| vLLM (local) | `openai_compatible` | `http://localhost:8000/v1` |
| LM Studio (local) | `openai_compatible` | `http://localhost:1234/v1`, with `OPENAI_COMPATIBLE_JSON_MODE=json_schema` |
| Gemini | `gemini` | (not needed) |

Provider options go in `LLM_EXTRA_BODY` (a JSON object merged into each request); the
Gemini adapter has its own thinking budgets. The results above were measured with the models
they name; another model needs its own evaluation (`mlrag eval`). Former settings
(`GEMINI_API_KEY`, `GEMINI_ANSWER_MODEL`, `JUDGE_PROVIDER=groq`...) still work, with a
deprecation warning.

**Privacy.** With an LLM configured, every question and its retrieved articles are sent to
the LLM provider configured by the operator, under that provider's terms; the page says so.
A local server keeps them on the machine. Logs never record question text.

## Project structure

```
src/morocco_legal_rag/
├── ingest/       PDF text in logical order, OCR fallback, articles, AR/FR alignment
├── chunking/     article and alinéa chunks, token cap, report
├── index/        BM25 analyzers, BGE-M3 embedder, rerankers, hybrid index store
├── retrieve/     hybrid search, law resolution, Darija/Arabizi query rewriting, caches
├── lang/         script detection, Darija lexicon, Arabizi spellings
├── generate/     prompt, LLM answers, extractive fallback, citation checks, scope check
├── llm/          provider adapters (OpenAI-compatible, Gemini), the shared HTTP call
├── evaluation/   golden set, eval harness, answer judge, review checklist
├── api/          FastAPI service, rate limit, latency probe
├── ui/           Streamlit page (French / Arabic)
└── cli.py        the `mlrag` commands
data/             manifest, parse profiles, lexicon, scope list, golden set (sources and indexes gitignored)
docs/             design docs, deployment guides, evaluation reports (docs/results/)
tests/            unit and integration tests, fixture PDFs
docker/, Dockerfile, docker-compose.yml
```

## Limitations

- **Small corpus.** Four texts. The Dahir des Obligations et Contrats and the Constitution
  are not ingested; questions about them are refused.
- **Faithfulness is checked mechanically, not semantically.** Quotes, numbers and cited
  articles are verified, but a paragraph can still add unquoted context taken from the
  article (who a rule applies to, its condition), and the LLM judge for that is not
  calibrated yet.
- **French false refusals (17 of 56, 30%).** 15 are refused before the model: in 12 of
  those the right article is in the top 5 but the reranker scores it under the threshold.
- **Depends on the LLM provider.** Hosted free tiers have daily quotas and outages (on 7
  December 2026 the evaluated one answered "overloaded" to most calls); answers then fall
  back to quotes.
- **Older French versions.** The French texts predate the consolidated Arabic ones (Code du
  travail: 2011 against 2026); articles whose versions differ are flagged.
- **Darija and Arabizi are thinly evaluated.** 12 reviewed Darija questions; the 16 Arabizi
  questions are unreviewed drafts.
- **No public deployment.** A free Oracle Cloud guide is written ([docs/DEPLOY_ORACLE.md](docs/DEPLOY_ORACLE.md)) but not run.

## Roadmap

- Calibrate the faithfulness judge with human labels
- Ingest the Dahir des Obligations et Contrats and the Constitution
- Lower French false refusals without tuning on the golden set
- Review the Arabizi golden questions and fill the rewrite references
- Deploy on Oracle Cloud Always Free

Open work is tracked in [issues](https://github.com/0khacha/morocco-legal-rag/issues).
Released versions: [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE). The legal texts belong to their official publishers and are not
redistributed here.

## Not legal advice

This is general legal information, not legal advice. Answers can be wrong or out of date,
and laws change. Check the official text published in the Bulletin officiel and consult a
lawyer (or an adoul for family matters) before acting on anything it says.
