# morocco-legal-rag

[![CI](https://github.com/0khacha/morocco-legal-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/0khacha/morocco-legal-rag/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

**Ask a question about Moroccan law in French, Arabic or Darija; get the exact article that
answers it, quoted and cited, or an honest "not found".**

![Demo: a French and an Arabic question, an article opened in both languages, the Arabic labels](docs/demo.gif)

## Key features

- **Cited or refused.** Every answer quotes a retrieved article, and each quote is checked
  against the article's text; low-confidence and out-of-scope questions are refused.
- **Bilingual, Arabic first.** Official Arabic and French texts are paired article by
  article; Arabic is authoritative, and outdated French translations are flagged.
- **Darija and Arabizi.** Questions in Moroccan Arabic (Arabic or Latin script) are
  rewritten into legal MSA and French by Gemini, with a human-reviewed lexicon as fallback.
- **Hybrid retrieval.** BM25 per law and language plus BGE-M3 dense vectors, fused, then
  reranked by bge-reranker-v2-m3 in int8 ONNX; named articles ("article 39") are looked up
  directly.
- **Measured.** A 167-question golden set and `mlrag eval`: recall, MRR, refusal rates,
  citation accuracy, per language and per law, with every report committed.

## Architecture

```mermaid
flowchart LR
    subgraph Offline
        A[Official PDFs<br/>AR + FR] --> B[Ingest<br/>text order, OCR,<br/>AR/FR pairing]
        B --> C[Chunk<br/>by article and alinéa]
        C --> D[(Hybrid index<br/>BM25 + BGE-M3 in Qdrant)]
    end
    subgraph Query
        Q[Question<br/>FR / AR / Darija] --> R[Darija rewrite<br/>Gemini or lexicon]
        R --> S[Search<br/>BM25 + dense, RRF]
        D --> S
        S --> T[Rerank<br/>bge-reranker-v2-m3 int8]
        T --> U{Score and<br/>scope check}
        U -- below threshold --> X[Refusal]
        U -- ok --> G[Generate<br/>quote-based answer]
        G --> V{Citation check}
        V -- quotes verified --> Y[Answer + sources]
        V -- fails twice --> X
    end
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). All documentation:
[docs/](docs/README.md).

## Results

**AI-reviewed golden set:** 151 questions (124 answerable, 27 with no answer in the texts).
An AI reviewer checked every question against its articles; a human checked a sample of 20,
with 20/20 agreement ([review](docs/results/review_report.md)). Default settings, extractive
MockLLM answers. Report: [eval-full-default.md](docs/results/eval-full-default.md).

| Measure | Overall (n=124) | French (n=56) | Arabic (n=56) | Darija (n=12) |
|---|---|---|---|---|
| Recall@5 (expected article in the top 5) | 89% (110/124) | 89% | 88% | 92% |
| MRR | 0.794 | 0.799 | 0.780 | 0.833 |
| False refusals (answerable questions refused) | 16% | 27% | 9% | 0% |
| Correct refusals (no-answer questions refused), held out | 82-89% | | | |
| Citation accuracy (cited article is an expected one) | 74% | | | |

n counts answerable questions; correct refusals are measured on the 27 no-answer ones.
The refusal threshold was tuned on these questions (93% correct refusals there); the
held-out range comes from leave-one-out and 50/50 splits. The Darija column uses the Gemini
rewriter (the default when `GEMINI_API_KEY` is set).

**Provisional, Darija and Arabizi:** 30 questions, 14 Darija (reviewed) and 16 Arabizi
(drafts, not yet reviewed). Too few for more than a direction.

| 26 answerable questions | Lexicon only | Gemini rewrite (default) |
|---|---|---|
| Recall@5, Darija / Arabizi | 50% / 71% | 92% / 100% |
| False refusals | 18/26 | 0/26 |

**Serving:** in the API container (16 CPUs), median 1.9 s per French or Arabic question; on
2 cores (a local estimate for free hosting), about 4 s, and 6 to 9 s for Darija. Memory about
2 GiB. See [docs/DEPLOY.md](docs/DEPLOY.md).

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12) and, for the demo,
Docker. The source PDFs are not in the repository: `mlrag fetch` downloads them from the
official URLs in [`data/manifest.yaml`](data/manifest.yaml) and checks their SHA-256.

```bash
git clone https://github.com/0khacha/morocco-legal-rag && cd morocco-legal-rag
uv sync --frozen --extra ml --extra onnx --extra api --extra ui
uv run mlrag fetch          # the official PDFs into data/raw/, checksums verified
uv run mlrag ingest && uv run mlrag chunk && uv run mlrag index   # builds data/index, data/qdrant

# run with uv
uv run mlrag ask "Quelle est la durée de la période d'essai ?"
uv run mlrag serve          # API on http://127.0.0.1:8010 (docs at /docs)
uv run mlrag ui             # page on http://127.0.0.1:8510

# or with docker compose (mounts ./data)
docker compose up --build   # API on :8010, page on :8510
```

Optional: set `GEMINI_API_KEY` in `.env` (see [`.env.example`](.env.example)) for Gemini
rewriting of Darija questions; without it, the reviewed lexicon is used. Development:
`uv sync`, then `make check` (see [CONTRIBUTING.md](CONTRIBUTING.md)); tests use fake models
and need neither the PDFs nor a key.

## Project structure

```
src/morocco_legal_rag/
├── ingest/       PDF text in logical order, OCR fallback, articles, AR/FR alignment
├── chunking/     article and alinéa chunks, token cap, report
├── index/        BM25 analyzers, BGE-M3 embedder, rerankers, hybrid index store
├── retrieve/     hybrid search, law resolution, Darija/Arabizi query rewriting, caches
├── lang/         script detection, Darija lexicon, Arabizi spellings
├── generate/     prompt, MockLLM, citation enforcement, scope check
├── evaluation/   golden set, eval harness, review checklist
├── api/          FastAPI service, rate limit, latency probe
├── ui/           Streamlit page (French / Arabic)
└── cli.py        the `mlrag` commands
data/             manifest, parse profiles, lexicon, scope list, golden set (sources and indexes gitignored)
docs/             design docs, deployment guides, evaluation reports (docs/results/)
tests/            unit and integration tests, fixture PDFs
docker/, Dockerfile, docker-compose.yml
```

## Limitations

- **Small corpus.** Four texts: Code du travail, Code de la famille, law 09-08 and decree
  2-09-165. The DOC and the Constitution are not ingested; questions about them are refused.
- **French false refusals (27%).** In 12 of the 15, the right article is in the top 5 but
  the reranker scores it below the refusal threshold; 3 retrieve the wrong article.
- **Older French versions.** The French texts predate the consolidated Arabic ones (Code du
  travail: 2011 against 2026); articles whose versions differ are flagged.
- **Darija and Arabizi are thinly evaluated.** 12 reviewed Darija questions; the 16 Arabizi
  questions are unreviewed drafts. Darija relies on Gemini (on the free tier, Google may use
  the questions) or a 64-term lexicon.
- **Extractive answers.** Answers quote articles; no model rephrases them yet, and key-fact
  coverage is a lexical proxy, not a faithfulness judge.
- **No live demo.** Free Docker hosting on Hugging Face ended; a free Oracle Cloud guide is
  written but not deployed.

## Roadmap

- Ingest the Dahir des Obligations et Contrats and the Constitution
- Review the Arabizi golden questions and fill the rewrite references
- Close the "refuses to pay" / "stops paying" vocabulary gap (g146) without tuning on it
- Deploy the demo on Oracle Cloud Always Free
- Answers written by an LLM, checked by the citation enforcer and an LLM judge

Released versions: [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE). The legal texts belong to their official publishers and are not
redistributed here.

## Not legal advice

This is a research and portfolio project. Answers can be wrong or out of date, and laws
change. Check the official text and consult a lawyer (or an adoul for family matters)
before acting on anything it says.
