# Deploying the API and the web page

One image runs either service. The entrypoint picks the mode: `api` (FastAPI on 8000
inside the container), `ui` (Streamlit on 8501 inside), `space` (both in one container, the page on 7860), `warmup`
(download the models), or any other command.

## What the image holds, and what it does not

| Part | Where it comes from |
|---|---|
| Code and dependencies (CPU PyTorch, ONNX Runtime, FastAPI, Streamlit) | built into the image |
| Settings read at runtime: `data/manifest.yaml`, `data/laws`, `data/scope`, `data/lexicons` | copied into the image |
| Index: `data/index` (BM25), `data/qdrant` (vectors), `data/processed` (chunks) | mounted (compose) or fetched at build time (`HF_DATA_REPO`) |
| Models: BGE-M3 and bge-reranker-v2-m3 (Hugging Face Hub), and the int8 reranker export (`data/models/onnx`) | a volume, downloaded on first start; or baked in with `BAKE_MODELS=1` |

The source PDFs (`data/raw`) never go into the image.

## API

`POST /ask` (an answer with sources, or a refusal with its reason), `POST /ask/stream`
(the same, with progress steps), `GET /articles/{law}/{number}`, `GET /laws`, `GET /queue`,
`GET /health`, `GET /ready`; interactive docs at `/docs`. One question is answered at a
time; `/ask` allows 10 questions per minute per client IP (`RATE_LIMIT_PER_MINUTE`).
`POST /search` (retrieval only) exists only with `DEBUG_SEARCH=true`.

## docker compose (local)

```bash
uv run mlrag index                 # once, on the host: builds data/index, data/qdrant, data/processed
docker compose up --build          # API on http://localhost:8010, page on http://localhost:8510
```

- `./data` is mounted at `/app/data`, so the int8 reranker export lands in
  `data/models/onnx` on the host and is reused.
- The Hub models download once into the `hf-cache` volume. The first start takes several
  minutes; `/ready` answers 503 with the reason until the models are loaded, and the health
  check gives the API 10 minutes before it counts failures.
- The API is limited to 4 GB of memory (`mem_limit`).
- `docker compose run --rm api warmup` downloads the models without starting the API.

Models in the image instead of a volume (bigger image, no download on start):

```bash
docker build --build-arg BAKE_MODELS=1 -t morocco-legal-rag .
```

## Hugging Face Space (Docker SDK)

**No longer free (checked 5 December 2026).** Hugging Face now requires a paid plan (PRO
for a personal account) to create a Docker or Gradio Space, the free CPU tier included;
free accounts keep static Spaces and up to 2 Gradio Spaces on ZeroGPU. The Streamlit SDK
(no Dockerfile) was retired in April 2025 and could not run the API beside the page anyway.
The free option is now [Oracle Cloud Always Free (ARM)](DEPLOY_ORACLE.md). The steps below
still apply to a paid Space.

The CPU tier (2 vCPU, 16 GB RAM, non-persistent disk) is enough for memory (see
"Measured in the container" below); with 2 vCPUs, expect answers slower than the local
figures.

1. **Publish the index data** to a dataset repo (private is fine). The index is fetched at
   build time, not built there: building it needs the source PDFs and an embedding pass,
   which a Space build should not do.

   ```bash
   uv run mlrag index
   uv run python scripts/space/pack_data.py --upload <user>/<dataset>   # needs `hf auth login`
   ```

2. **Create the Space** with the Docker SDK. Push this repository to it, with
   `docs/space/README.md` as the Space's `README.md` (its front matter sets `sdk: docker` and
   `app_port: 7860`).

3. **Space settings:**
   - variable `HF_DATA_REPO=<user>/<dataset>`: the Dockerfile's build argument of the same
     name fetches and unpacks the archive into `data/`;
   - secret `HF_TOKEN` if the dataset is private (the build reads it through a secret
     mount; locally: `docker build --secret id=HF_TOKEN,env=HF_TOKEN ...`);
   - variables `LLM_PROVIDER`, `LLM_MODEL` (and `LLM_BASE_URL` for an
     `openai_compatible` provider) and secret `LLM_API_KEY` (all optional; see the provider
     table in the README): with them, `QUERY_REWRITER=auto` (the default) rewrites Darija
     and Arabizi questions with the LLM; without them, with the reviewed lexicon. Set the
     key as a *secret*, not a variable, so it is not shown in the Space settings or copied
     to duplicates of the Space. It is read at run time only, never at build time, and
     `.env` is excluded from the build context.

   **When the provider's quota runs out** (HTTP 429), or it is overloaded (503), times out
   (`REWRITER_TIMEOUT`, 8 s) or answers badly, the question falls back to the lexicon rewrite at once
   (`LLM_RATE_LIMIT_WAIT=0`, the default: a visitor never waits for a retry), with a
   warning in the logs; the answer still works, as it does without an LLM. Keep the default
   `REWRITE_LLM_LONG_FRENCH=false` so French and Arabic questions never use the quota.
   Rewrites are cached in `data/cache/rewrites.jsonl`, which the free tier's
   non-persistent disk loses on restart.

   **Privacy.** What the LLM provider may do with what it receives depends on its terms
   (some free tiers use it to improve their products, and people may read it). With an LLM
   configured, `/ready` reports `llm_rewriting: true` (and `llm_answers: true` when it
   writes the answers) and the page says, under the title, in French or Arabic, that the
   question goes to the LLM provider chosen by the operator, and asks visitors not to
   include personal details. Read your provider's terms; the texts are `privacy_llm` and
   `privacy_llm_answers` in `ui/texts.py`.

4. **On first start** the container runs in `space` mode (the entrypoint sees `SPACE_ID`):
   the API on `127.0.0.1:8000`, the page on port 7860. The models download from the Hub into
   the cache, and the int8 reranker export is built; with the free tier's non-persistent
   disk this happens again after each restart. Build with `BAKE_MODELS=1` (a Space variable)
   to trade a bigger image for a faster start.

In `space` mode `DEBUG_SEARCH` is forced off, and `/search` also refuses whenever `SPACE_ID`
is set. `TRUST_FORWARDED_FOR=true`, so the rate limit (10 questions per minute per IP) uses
the client address the Space proxy forwards.

### `SPACE_MODE`: fewer reranked chunks

In `space` mode the entrypoint sets `SPACE_MODE=true` (a Space variable `SPACE_MODE=false`
turns it off); set it yourself on any small CPU host (see [DEPLOY_ORACLE.md](DEPLOY_ORACLE.md)).
It fills in, unless they are set explicitly: `RERANK_QUERY=msa` (an LLM rewrite is
reranked once, against its MSA query, instead of twice), `RERANK_CANDIDATES=15`,
`RERANK_POOL_EXTRA=1` (instead of 3) and `RERANK_POOL_MAX=20`. Reranking is most of the
time on a CPU, and its cost follows the number of (query, chunk) pairs scored.

Candidates and pool, chosen on the 151 reviewed questions (development machine, 8 cores; pairs per question,
French and Arabic / Darija; these runs reranked the LLM rewrites twice):

| Preset | Pairs FR, AR / Darija | Recall@5 | False refusals |
|---|---|---|---|
| defaults | 14.0 / 40.0 | 110/124 | 20 |
| **15 candidates, 1 extra, cap 20** | 13.6 / 33.6 | 109/124 | 21 |
| 12 candidates, cap 14 | 10.9 / 27.1 | 106/124 | 22 |
| 10 candidates, cap 12 | 9.3 / 23.3 | 104/124 | 23 |

The chosen one is the cheapest within one question of the default recall. Cutting
candidates further saves more but loses 4 to 6 questions. Reports:
`docs/results/eval-full-*.md`.

**One rerank pass for Darija and Arabizi** (`RERANK_QUERY=msa` against `rewrites`, the
preset above otherwise, 2 cores; see the 2-CPU estimate below):

| Questions | `rewrites` (2 passes) | `msa` (1 pass) |
|---|---|---|
| 151 reviewed: Recall@5, MRR, false refusals | 109/124, 0.789, 21 | 109/124, 0.795, 21 |
| 30 Darija and Arabizi, drafts included: Recall@5 | 24/26 | 22/26 |
| Darija and Arabizi rerank, median / p90 | 8.0 s / 8.9 s | 4.0 s / 4.5 s |

It costs 2 Arabizi questions, both drafts (g161 and g165 drop out of the top 5), and
nothing on the 14 reviewed Darija questions (three move up). Reports:
`docs/results/eval-bench-bge-*2cpu.md`, `docs/results/provisional/eval-bench-dz-*-2cpu.md`.

### Local 2-CPU estimate

**Local 2-CPU estimate, not measured on a 2-vCPU host.** 5 December 2026, the development
machine (8 physical cores) with the eval process pinned to 2 physical cores (CPU affinity) and 2
threads, the int8 bge reranker, `SPACE_MODE` preset, 151 reviewed questions and the 30
Darija and Arabizi ones, retrieval candidates from the cache (so the query embedding is not
timed). Rerank time per question:

| Local 2-CPU estimate | Median | p90 |
|---|---|---|
| French and Arabic (137 reranked) | 3.2 s | 5.2 s |
| Darija and Arabizi, `RERANK_QUERY=rewrites` (2 passes) | 8.0 s | 8.9 s |
| Darija and Arabizi, `RERANK_QUERY=msa` (1 pass, the preset) | 4.0 s | 4.5 s |

Add the query embedding (one query for French and Arabic, three for an LLM rewrite) and,
for Darija and Arabizi, the rewriter call (1 to 4 s with `gemini-2.5-flash` when it was
tried live; it falls back to the lexicon after `REWRITER_TIMEOUT`, 8 s). So expect roughly 4 s for a French or Arabic
question and 6 to 9 s for a Darija or Arabizi one on 2 cores as fast as the development machine's;
a shared vCPU or an Ampere core may be slower. Measure on the host (`LATENCY_PROBE`) before
quoting a figure.

### A smaller reranker: jina-reranker-v2-base-multilingual (benchmarked, not adopted)

`jinaai/jina-reranker-v2-base-multilingual` (278M parameters against 568M), the int8 ONNX
file its repo ships (`RERANKER_BACKEND=onnx-hub`), same settings and 2 cores as above.
Refusals at the default threshold (0.05, tuned for bge) are not comparable, so the last row
compares both at the threshold where each refuses 25 of the 27 no-answer questions:

| Local 2-CPU estimate | bge-reranker-v2-m3 (int8) | jina-reranker-v2 (int8) |
|---|---|---|
| Recall@5, 151 reviewed | 109/124 | 107/124 |
| Recall@5, 30 Darija and Arabizi | 24/26 | 22/26 |
| MRR | 0.789 | 0.687 |
| Citation accuracy (extractive) | 74% | 55% |
| Rerank, French and Arabic, median / p90 | 3.2 s / 5.2 s | 1.4 s / 1.7 s |
| Rerank, Darija and Arabizi (2 passes), median / p90 | 8.0 s / 8.9 s | 3.4 s / 3.8 s |
| False refusals at 25/27 correct refusals | 21 (threshold 0.05) | 11 (threshold 0.15) |
| License | Apache-2.0 | CC-BY-NC-4.0 (non-commercial) |

Recall@5 is within 2 questions, and it reranks about 2.3 times faster, but it puts the
right article first less often (MRR -0.10, citation accuracy -19 points, the answer cites
the first article) and its license forbids commercial use. bge stays the default. The jina
runs had less free memory on the development machine (under 2 GB) than the bge ones; that could only
slow jina. Reports: `docs/results/eval-bench-jina-2cpu.md`,
`docs/results/provisional/eval-bench-dz-jina-2cpu.md`.

## Measured in the container

4 December 2026, the `api` service on Docker Desktop (WSL 2, 16 CPUs, `--memory 4g`),
models and `./data` mounted, the int8 reranker:

| Measure | Value |
|---|---|
| Start to `/ready` (models already downloaded) | 20 s |
| Memory after loading | 1.8 GiB (cgroup) |
| Memory after 38 questions | 2.0 GiB (cgroup: 1.6 GiB process memory + 0.4 GiB file cache); process resident peak 3.0 GiB, counting memory-mapped model files |
| Latency per question, extractive answers (6 example questions x 3 + 20 golden questions, warm) | median 1.9 s, p90 2.1 s, max 2.6 s; first question 2.6 s |
| A named article ("Que dit l'article 39 du Code du travail ?") | 0.15 s (direct lookup, no reranking) |
| Image size | 3.06 GB (models not included; see "Image size") |

Latency is the full `POST /ask` round trip. Most of it is the reranker scoring each
candidate pair on its own. These answers were extractive (no model call); with an LLM
writing the answers, add the answer call: see
[latency-gemini.md](results/latency-gemini.md) (7 December 2026, native, not in the container).

## Image size

`docker images` shows 3.06 GB (Docker Desktop's figure). The layers themselves add up to
2.35 GB, and 2.17 GB of that is the Python environment (`uv sync`). The base image (Debian +
Python) is about 135 MB and the uv binary 43 MB. The biggest packages in the environment
(unpacked, 4 December 2026):

| Package | MB | Pulled in by | Needed at runtime? |
|---|---|---|---|
| torch (CPU) | 809 | `ml` (BGE-M3 embedder via sentence-transformers) | yes, for the embedder |
| pyarrow | 170 | streamlit | yes (page) |
| transformers | 126 | sentence-transformers, the ONNX reranker's tokenizer | the tokenizer only |
| pymupdf (+ layout) | 116 | ingestion (PDF text) | no |
| scipy (+ libs) | 139 | scikit-learn | no |
| pandas | 81 | streamlit | yes (page) |
| onnxruntime | 78 | `onnx` (int8 reranker) | yes |
| sympy | 74 | torch, onnxscript | no |
| scikit-learn | 49 | sentence-transformers | no |
| onnx, onnxscript | 31+ | building the int8 export | only to build it |

**Later, not done:** export the BGE-M3 embedder to ONNX too (as the reranker is), so the
runtime image needs neither torch nor sentence-transformers. Estimate: torch, sympy,
networkx, scikit-learn and scipy go (about 1.1 GB); a runtime extra that also leaves out
pymupdf, the ONNX export tools and the uv binary saves about 1.3 GB in all, so layers of
roughly 1.05 GB instead of 2.35 GB. Keeping the embedder in fp32 ONNX keeps the vectors (and the
index and the evaluation) unchanged; quantising it would need a re-index and a new
evaluation. The memory saving at runtime is not estimated.

## Settings

All settings are environment variables (see `.env.example`). For the API:

| Variable | Default | Meaning |
|---|---|---|
| `RATE_LIMIT_PER_MINUTE` | 10 | questions per client IP per minute (0: no limit) |
| `MAX_QUESTION_CHARS` | 1000 | longer questions get 422 |
| `TRUST_FORWARDED_FOR` | false | take the client IP from `X-Forwarded-For` (behind a proxy) |
| `DEBUG_SEARCH` | false | serve `POST /search` (retrieval only); never on a Space |
| `API_PORT` | 8010 | port of `mlrag serve`, and compose's host port for the API |
| `UI_PORT` | 8510 | port of `mlrag ui`, and compose's host port for the page |
| `API_URL` | the local `API_PORT`; `http://api:8000` in the `ui` container | the API the page calls |
