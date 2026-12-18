#!/usr/bin/env bash
# Sample GPU utilization and memory once per second until Ctrl+C.
# Usage: scripts/sample_gpu.sh results/gpu_E1_parallel4.csv
set -euo pipefail
OUT="${1:?usage: sample_gpu.sh <output.csv>}"
mkdir -p "$(dirname "$OUT")"
exec nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used,memory.total --format=csv -l 1 > "$OUT"
