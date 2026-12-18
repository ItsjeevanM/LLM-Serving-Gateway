# Architecture

## Components
```
Client (curl / load tester)
   |  HTTP (SSE for streaming)
   v
FastAPI Gateway  ----------------------> /metrics  --> Prometheus (optional Grafana)
  - auth + rate limiter (per API key)
  - cache (exact match, temp=0, non-stream)
  - bounded queue + semaphore (max in-flight)
  - timeout + error mapping
  - metrics collector
   |  HTTP (OpenAI-compatible)
   v
llama.cpp llama-server  (GGUF model, GPU offload, N parallel slots)
```

## Request lifecycle
1. Request arrives with `Authorization: Bearer <key>`.
2. Auth check -> unknown key = 401.
3. Rate limiter (token bucket per key) -> exceeded = 429.
4. Cache lookup (only if `stream=false` and `temperature=0`) -> hit returns immediately.
5. Enqueue. If queue is full -> 503 with `Retry-After`.
6. Wait for a semaphore slot (max in-flight = configurable, default = llama-server `--parallel`).
7. Forward to llama-server; for streaming, relay chunks as SSE and record TTFT on the first token.
8. On completion record latency, token count, tokens/sec; store in cache if eligible.
9. On upstream timeout -> 504; on upstream error -> 502.

## Module layout
```
servelm/
  app/
    main.py          # FastAPI app, routes
    config.py        # env/YAML settings (pydantic-settings)
    auth.py          # API key validation
    ratelimit.py     # token bucket
    queue.py         # bounded queue + semaphore
    upstream.py      # httpx async client to llama-server, streaming relay
    cache.py         # exact-match LRU with TTL
    metrics.py       # prometheus_client metrics
    schemas.py       # pydantic request/response models
  tests/
    test_ratelimit.py
    test_queue.py
    test_cache.py
    test_api.py      # uses a fake upstream
  bench/
    load_test.py     # async load generator
    run_matrix.py    # runs the experiment matrix, writes CSVs
    plot.py          # charts from CSVs
    prompts.jsonl    # fixed prompt set (committed, seeded)
    quality_check.py # optional Q4 vs Q8
  results/           # CSVs, charts, screenshots (committed)
  docs/              # PRD, ARCHITECTURE, EVALUATION, demo link
  scripts/
    run_llama_server.ps1 / .sh
  Dockerfile
  docker-compose.yml
  prometheus.yml
  requirements.txt
  README.md
  CLAUDE.md
```

## Key design decisions
- **Gateway in front of llama-server:** llama-server already does continuous batching; our value is protection, observability, and measurement.
- **Async httpx + FastAPI:** streaming relay without blocking.
- **In-memory cache and rate limiter:** acceptable for single instance; documented limitation (would use Redis when scaling out).
- **Metrics via `prometheus_client`:** standard, interviewer-recognizable.

## Metrics (names are fixed so docs and code agree)
- `servelm_requests_total{status}` counter
- `servelm_queue_depth` gauge
- `servelm_inflight` gauge
- `servelm_ttft_seconds` histogram
- `servelm_request_latency_seconds` histogram
- `servelm_tokens_generated_total` counter
- `servelm_cache_hits_total` / `servelm_cache_misses_total` counters

## Known limitations (put these in the README, honesty helps)
- Single node, single GPU.
- Cache and rate limiter are per-process.
- Token counts come from upstream usage fields; streaming counts are approximate if upstream omits usage.
