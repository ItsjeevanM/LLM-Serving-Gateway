# Environment record

Fill this in on Day 1 and re-check before every benchmark run. Never leave a guess here.

| Item | Value |
|------|-------|
| GPU / VRAM | TODO(measure) |
| NVIDIA driver / CUDA | TODO(measure) |
| OS | TODO(measure) |
| llama.cpp build (version/commit, CUDA or CPU) | TODO(measure) |
| Model file (name, size, quant) | TODO(measure) |
| llama-server exact flags (`-c`, `-np`, `-ngl`, ...) | TODO(measure) |
| Python version | TODO(measure) |
| Gateway git commit | TODO(measure) |
| Gateway settings (`SERVELM_*`) used per experiment | TODO(measure) |

`bench/run_matrix.py` also writes `results/env_<exp>_<label>_<time>.json` for each run. Pass
`--server-flags` and `--model` so those fields are recorded instead of showing "NOT RECORDED".
