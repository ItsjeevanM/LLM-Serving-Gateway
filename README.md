# Serv-LLM: LLM Serving Gateway

A FastAPI gateway in front of llama.cpp's `llama-server` that adds request queueing, per-key rate limiting, response caching, token streaming and Prometheus metrics, benchmarked under concurrent load on a 6 GB laptop GPU.

> **Scope:** this project builds the serving layer and measures it. The inference itself (including batching across parallel slots) is done by llama.cpp.

## Results at a glance
Qwen2.5-1.5B-Instruct (Q4_K_M) on an NVIDIA GeForce RTX 4050 Laptop GPU (6 GB). Medians of 3 repetitions of a fixed 50-prompt set, `max_tokens` 128, temperature 0. Streaming throughput counts streamed chunks as tokens, so it is approximate.

| Metric | Result |
|--------|--------|
| Throughput, 1 client | 132 tok/s (129.9 to 132.5) |
| Throughput, 4 clients (4 slots) | 287 tok/s (2.2x the single client) |
| Throughput, 16 clients | 304 tok/s (flattens near the slot count) |
| Batching: 4 slots vs 1 slot, 8 clients | 323 vs 134 tok/s, **2.4x**; p50 latency 2.40 s vs 5.87 s; p50 time to first token 1.24 s vs 5.08 s |
| Gateway overhead, 1 client | p50 latency 0.960 s vs 0.930 s direct: **about +30 ms (3%)**; p50 time to first token 37 ms vs 26 ms |
| Response cache (repeated prompts) | p50 latency 1.08 s without, 10.9 ms with the cache; 144 hits / 11 misses (93% hit rate) |
| Soak, 16 clients, 5 minutes | **996 requests, 0 errors**; 319 tok/s; p95 latency 5.69 s; in-flight and queue depth back to 0 afterwards |

Charts (generated from `results/summary.csv`):

![E1 latency vs concurrency](results/charts/e1_latency_vs_concurrency.png)
![E1 throughput vs concurrency](results/charts/e1_throughput_vs_concurrency.png)
![E2 batching](results/charts/e2_batching_throughput.png)
![E3 cache](results/charts/e3_cache_latency.png)
![E4 gateway overhead](results/charts/e4_gateway_overhead.png)

GPU during a benchmark run (4 slots): 78% utilization, 65 W of 90 W, about 1.4 GB of 6 GB VRAM in use. See `results/gpu_snapshot.png`.

## Architecture
```
client -> [ FastAPI gateway ] -> llama-server (GPU, model loaded once)
           auth -> rate limit -> cache -> bounded queue -> upstream call
           metrics recorded at every step
```
1. **Auth:** static API keys, compared in constant time. Unknown key gives 401.
2. **Rate limit:** token bucket per key. Over the limit gives 429 with `Retry-After`.
3. **Cache:** exact-match LRU with TTL, only for non-streaming requests at temperature 0.
4. **Admission queue:** at most `max_inflight` requests run and `max_queue` wait. When both are full the gateway answers 503 immediately instead of letting latency grow without bound.
5. **Upstream call:** timeouts map to 504 and upstream failures to 502. The queue slot is always released, including on errors and client disconnects.
6. **Streaming:** the first chunk is read before replying, so failures before any token still return a proper status code. Time to first token is measured from the start of the request, so it includes queue wait.

Details: `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/API_SPEC.md`.

## Features
- OpenAI-style chat endpoint (`POST /v1/chat`) with SSE streaming
- Bounded queue, timeouts and clean 401/422/429/502/503/504 errors
- Per-API-key rate limiting
- Exact-match response cache (temperature 0)
- `GET /metrics` (Prometheus) and `GET /health`
- 32 automated tests that run against a fake upstream, so no GPU is needed
- Reproducible benchmark harness with recorded environments

## Quickstart (Windows, PowerShell)
1. Download a llama.cpp Windows CUDA build and the matching CUDA runtime DLLs from the official releases page (`github.com/ggml-org/llama.cpp`), and extract both into one folder.
2. Download `qwen2.5-1.5b-instruct-q4_k_m.gguf` from `Qwen/Qwen2.5-1.5B-Instruct-GGUF` on Hugging Face. Large files are not stored in this repo.
3. Start the model server:
```powershell
& "C:\path\to\llama-server.exe" -m "C:\path\to\qwen2.5-1.5b-instruct-q4_k_m.gguf" -c 8192 -np 4 -ngl 99 --host 127.0.0.1 --port 8080
```
4. Set up and start the gateway (in another window):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # set SERVELM_API_KEYS to a key of your choice
pytest -q                   # 32 tests
uvicorn app.main:app --port 8000
```
5. Send a streamed request:
```powershell
'{"messages":[{"role":"user","content":"Explain TCP in two sentences."}],"max_tokens":64,"stream":true}' | Out-File -Encoding ascii body.json
curl.exe -N http://127.0.0.1:8000/v1/chat -H "Authorization: Bearer YOUR-KEY" -H "Content-Type: application/json" -d "@body.json"
```
Use the same key you put in `.env`. Docker files are included but were not tested.

## Reproduce the benchmarks
Run from the repo root with both servers up. The commands and settings used for each experiment are in `docs/ENV.md` and in the `bench/run_matrix.py` docstring.
```powershell
python -m bench.run_matrix --exp E1 --label parallel4 --concurrency 1,2,4,8,16 --api-key YOUR-KEY --server-flags "-c 8192 -np 4 -ngl 99" --model "qwen2.5-1.5b-instruct-q4_k_m"
python -m bench.plot
```
Outputs: `results/raw/*.csv` (per-request rows), `results/summary.csv`, `results/env_*.json`, `results/charts/*.png`, plus metrics snapshots (`results/metrics_after_soak.txt`, `results/metrics_after_cache.txt`).

## Findings and trade-offs
- **Batching is where the throughput comes from.** Throughput rises about 2.2x from 1 to 4 clients and then flattens near 300 tok/s. With a single slot, extra clients only add waiting.
- **The queue converts overload into waiting, not failures.** Beyond 4 clients the time to first token climbs (0.07 s at 4 clients, 1.26 s at 8, 3.46 s at 16) while throughput stays flat, and nothing fails: the 5-minute soak had 0 errors in 996 requests.
- **The gateway's cost is small.** About 30 ms (3%) on a roughly 0.93 s request. This missed the 20 ms target set in the PRD, and the target was not changed afterwards.
- **Caching helps only when prompts repeat.** A hit takes about 11 ms instead of about 1.08 s. The 93% hit rate comes from a deliberately repetitive test (10 prompts repeated 5 times), so it is a best case.

## Limitations
- One machine, one small model, one synthetic 50-prompt set, 3 repetitions. Two runs of the same setting (8 clients, 4 slots) differed by about 6% in throughput, so read the numbers as ranges.
- Streaming throughput is approximate (chunks counted as tokens).
- With 2 clients, p95 latency (about 2.7 s) is much higher than p50 (about 1.1 s). This repeated across runs and was not investigated.
- GPU utilization during load was 78%, so the throughput ceiling is not explained by a saturated GPU. The cause was not investigated.
- No GPU memory timeline was recorded, only a single snapshot.
- The cache and rate limiter are in memory and per process (a multi-instance setup would need a shared store such as Redis). The cache key does not include a model name. Auth is static keys without TLS.
- The Docker files were not built or run.
- No comparison against other serving systems.

## Next steps
Serve a fine-tuned model through the gateway, add an evaluation harness with guardrail checks, and investigate the 2-client latency tail and the GPU utilization ceiling.

## Project docs
`docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/API_SPEC.md`, `docs/EVALUATION.md`, `docs/ENV.md`, `docs/NOTES.md`.
