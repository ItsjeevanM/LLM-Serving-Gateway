#!/usr/bin/env bash
# Start llama.cpp's llama-server. Configure via environment variables.
# VERIFY every flag against `llama-server --help` for YOUR build before relying on this (see CLAUDE.md).
#
# Required:  LLAMA_SERVER_BIN (path to llama-server), MODEL_PATH (path to .gguf)
# Optional:  PARALLEL (default 4), CTX_PER_SLOT (default 2048), NGL (GPU layers, default 99), PORT (default 8080)
set -euo pipefail

: "${LLAMA_SERVER_BIN:?set LLAMA_SERVER_BIN}"
: "${MODEL_PATH:?set MODEL_PATH}"
PARALLEL="${PARALLEL:-4}"
CTX_PER_SLOT="${CTX_PER_SLOT:-2048}"
NGL="${NGL:-99}"
PORT="${PORT:-8080}"

# llama-server splits the total context across parallel slots, so scale -c with PARALLEL.
CTX_TOTAL=$((CTX_PER_SLOT * PARALLEL))

echo "Starting: $LLAMA_SERVER_BIN -m $MODEL_PATH -c $CTX_TOTAL -np $PARALLEL -ngl $NGL --port $PORT"
echo "Record these flags with --server-flags when running benchmarks."
exec "$LLAMA_SERVER_BIN" -m "$MODEL_PATH" -c "$CTX_TOTAL" -np "$PARALLEL" -ngl "$NGL" --host 127.0.0.1 --port "$PORT"
