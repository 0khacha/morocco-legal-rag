# syntax=docker/dockerfile:1
# Moroccan law RAG: API + Streamlit page, CPU only.
#
#   docker build -t morocco-legal-rag .                                # models from a volume
#   docker build --build-arg BAKE_MODELS=1 -t morocco-legal-rag .      # models in the image
#   docker build --build-arg HF_DATA_REPO=<user>/<dataset> -t ...      # fetch the index data
#
# See docs/DEPLOY.md: docker compose (api + ui) and the Hugging Face Space.

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_HTTP_TIMEOUT=300 \
    UV_HTTP_RETRIES=10 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
WORKDIR /app

# Dependencies first (cached while only the code changes); CPU-only PyTorch (pyproject).
COPY pyproject.toml uv.lock README.md LICENSE ./
# The cache mount keeps downloaded wheels across builds, failed attempts included.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project \
        --extra ml --extra onnx --extra api --extra ui
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra ml --extra onnx --extra api --extra ui

# Settings files read at runtime (laws, scope, lexicon, manifest). The index, the Qdrant
# store and the processed chunks are mounted (compose) or fetched (HF_DATA_REPO).
COPY data/manifest.yaml ./data/manifest.yaml
COPY data/laws ./data/laws
COPY data/scope ./data/scope
COPY data/lexicons ./data/lexicons
COPY scripts/space ./scripts/space
COPY docker/entrypoint.sh /usr/local/bin/entrypoint

# Non-root, uid 1000 (what Hugging Face Spaces run as).
RUN useradd --create-home --uid 1000 user \
    && chmod +x /usr/local/bin/entrypoint \
    && chown -R user:user /app
USER user
ENV HOME=/home/user \
    HF_HOME=/home/user/.cache/huggingface \
    DATA_DIR=/app/data

# Optional: the index data from a Hugging Face dataset repo (scripts/space/pack_data.py).
ARG HF_DATA_REPO=""
# A private dataset needs the HF_TOKEN secret (a Space secret, or docker build --secret).
RUN --mount=type=secret,id=HF_TOKEN,uid=1000,required=false     if [ -n "$HF_DATA_REPO" ]; then       if [ -f /run/secrets/HF_TOKEN ]; then export HF_TOKEN="$(cat /run/secrets/HF_TOKEN)"; fi;       python scripts/space/fetch_data.py "$HF_DATA_REPO" data;     fi

# Optional: download the models and build the int8 reranker export into the image.
ARG BAKE_MODELS=0
RUN if [ "$BAKE_MODELS" = "1" ]; then mlrag warmup; fi

EXPOSE 8000 8501 7860
# No CMD: the entrypoint runs the Space mode on a Hugging Face Space, the API elsewhere.
ENTRYPOINT ["entrypoint"]
