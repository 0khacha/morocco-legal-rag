#!/bin/bash
# Container modes: api (FastAPI), ui (Streamlit), space (both, for a Hugging Face Space),
# warmup (download the models), or any other command.
set -euo pipefail

# Default: space on a Hugging Face Space (SPACE_ID is set there), api elsewhere.
default_mode=api
if [ -n "${SPACE_ID:-}" ]; then default_mode=space; fi
mode="${1:-$default_mode}"
case "$mode" in
  api)
    exec mlrag serve --host 0.0.0.0 --port "${PORT:-8000}"
    ;;
  ui)
    exec mlrag ui --host 0.0.0.0 --port "${PORT:-8501}" --api-url "${API_URL:-http://api:8000}"
    ;;
  space)
    # One container: the API on localhost, the page on the Space port. /search stays off,
    # and the client IP for the rate limit comes from the Space proxy.
    export DEBUG_SEARCH=false TRUST_FORWARDED_FOR=true
    mlrag serve --host 127.0.0.1 --port 8000 &
    mlrag ui --host 0.0.0.0 --port "${PORT:-7860}" --api-url http://127.0.0.1:8000 &
    wait -n  # stop the container when either process stops
    exit $?
    ;;
  warmup)
    exec mlrag warmup
    ;;
  *)
    exec "$@"
    ;;
esac
