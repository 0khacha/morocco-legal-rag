# Deploying the API and the demo page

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

## Hugging Face Space (Docker SDK, free CPU tier)

The free CPU tier (2 vCPU, 16 GB RAM, non-persistent disk) is enough for memory (see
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
     mount; locally: `docker build --secret id=HF_TOKEN,env=HF_TOKEN ...`).

4. **On first start** the container runs in `space` mode (the entrypoint sees `SPACE_ID`):
   the API on `127.0.0.1:8000`, the page on port 7860. The models download from the Hub into
   the cache, and the int8 reranker export is built; with the free tier's non-persistent
   disk this happens again after each restart. Build with `BAKE_MODELS=1` (a Space variable)
   to trade a bigger image for a faster start.

In `space` mode `DEBUG_SEARCH` is forced off, and `/search` also refuses whenever `SPACE_ID`
is set. `TRUST_FORWARDED_FOR=true`, so the rate limit (10 questions per minute per IP) uses
the client address the Space proxy forwards.

Latency on the Space has not been measured yet.

## Measured in the container

4 December 2026, the `api` service on Docker Desktop (WSL 2, 16 CPUs, `--memory 4g`),
models and `./data` mounted, the int8 reranker:

| Measure | Value |
|---|---|
| Start to `/ready` (models already downloaded) | 20 s |
| Memory after loading | 1.8 GiB (cgroup) |
| Memory after 38 questions | 2.0 GiB (cgroup: 1.6 GiB process memory + 0.4 GiB file cache); process resident peak 3.0 GiB, counting memory-mapped model files |
| Latency per question (6 demo questions x 3 + 20 golden questions, warm) | median 1.9 s, p90 2.1 s, max 2.6 s; first question 2.6 s |
| A named article ("Que dit l'article 39 du Code du travail ?") | 0.15 s (direct lookup, no reranking) |
| Image size | 3.06 GB (models not included; see "Image size") |

Latency is the full `POST /ask` round trip. Most of it is the reranker scoring each
candidate pair on its own.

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
