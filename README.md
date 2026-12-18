# servelm: LLM Serving Gateway

One-line pitch: a FastAPI gateway on top of llama.cpp that adds queueing, rate limiting, caching, streaming and metrics, benchmarked under concurrent load.

> Scope: this project builds the serving layer and measures it. The inference itself is done by llama.cpp.

## Results at a glance
| Metric | Value |
|--------|-------|
| Model / quant | TODO(measure) |
| GPU | TODO(measure) |
| Peak throughput (tokens/s) at N clients | TODO(measure) |
| p95 TTFT at 8 clients | TODO(measure) |
| Batching effect (parallel 1 -> 4) | TODO(measure) |
| Cache effect on repeated prompts | TODO(measure) |
| Gateway overhead (p50) | TODO(measure) |

(Insert 2 charts here.)

## Architecture
(Insert diagram + 5-line lifecycle from ARCHITECTURE.md.)

## Features
- OpenAI-style chat endpoint with SSE streaming
- Bounded queue, timeouts, clean 429/503/504 errors
- Per-API-key rate limiting
- Exact-match response cache (temperature 0)
- Prometheus metrics and health check
- Reproducible benchmark harness

## Quickstart
0. Copy `.env.example` to `.env` and set `SERVELM_API_KEYS`.
1. Download llama.cpp release and the model (link + exact filename).
2. Start the model server: `scripts/run_llama_server.*`
3. `pip install -r requirements.txt`
4. `uvicorn app.main:app --port 8000`
5. Try: curl example from `API_SPEC.md`.
6. Docker: `docker compose up`.

## Reproduce the benchmarks
Run from the repo root with the gateway and llama-server up (full list of examples in the `bench/run_matrix.py` docstring):

```
python -m bench.make_prompts            # once; commit bench/prompts.jsonl, never regenerate afterwards
python -m bench.run_matrix --exp E1 --label parallel4 --concurrency 1,2,4,8,16 --api-key KEY \
  --server-flags "<exact llama-server flags>" --model "<model file + quant>"
python -m bench.plot
```

Outputs: `results/raw/*.csv`, `results/summary.csv`, `results/env_*.json`, `results/charts/*.png`.
Fill in `docs/ENV.md` before the first run.

## Findings and tradeoffs
3-5 honest bullets (what improved, what didn't, why).

## Limitations and next steps
- Single node/GPU; in-memory cache and limiter (Redis for scale-out)
- Next: serve a fine-tuned model, add evaluation harness and guardrails

## Project docs
PRD, Architecture, API spec, Evaluation in `docs/`.
