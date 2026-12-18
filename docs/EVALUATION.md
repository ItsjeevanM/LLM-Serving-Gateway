# Evaluation Criteria and Benchmark Spec

## 1. Acceptance checklist (project is "done" when all Must items pass)
| # | Check | How verified |
|---|-------|--------------|
| A1 | Non-streaming and streaming chat work through the gateway | API tests + manual curl |
| A2 | Unknown API key -> 401; over limit -> 429; full queue -> 503; slow upstream -> 504 | Tests with fake upstream |
| A3 | `/metrics` exposes all metrics listed in `ARCHITECTURE.md` and values move under load | Scrape during a load run |
| A4 | 16 concurrent clients for 5 min with no crash, no deadlock, no leaked queue slots (inflight returns to 0) | Soak test |
| A5 | Unit + API tests pass on a fresh clone | `pytest` |
| A6 | README quickstart works on a fresh clone | Manual run |
| A7 | Every number in README/resume exists in `results/*.csv` | Manual audit |
| A8 | Environment recorded (GPU, driver, build, model, flags, commit) | `docs/ENV.md` |

## 2. Metrics
- **TTFT** (time to first token), p50/p95
- **End-to-end latency**, p50/p95/p99
- **Throughput:** total output tokens/sec across all clients
- **Per-request decode speed:** tokens/sec per request
- **Error rate** by status code
- **GPU memory and utilization** (sampled with `nvidia-smi` once per second during runs)
- **Gateway overhead:** (via gateway) minus (direct to llama-server) at concurrency 1

## 3. Experiment matrix
| Exp | Variable | Values | Fixed |
|-----|----------|--------|-------|
| E1 | Concurrency | 1, 2, 4, 8, 16 | parallel=4, cache off |
| E2 | Batching | llama-server `--parallel` 1 vs 4 | concurrency 8, cache off |
| E3 | Cache | on vs off | repeated prompt subset, temp 0 |
| E4 | Gateway overhead | direct vs via gateway | concurrency 1 |
| E5 | Soak | 16 clients, 5 min | parallel=4 |
| E6 (optional) | Quantization | Q4 vs Q8 | 30 prompts, compare output quality + speed |

Procedure per cell: warm-up 5 requests, then 3 repetitions of the full prompt set; report median and min-max.
Keep `max_tokens` and sampling settings identical across cells.
> Note: llama-server splits total context across parallel slots. Set `-c` so each slot gets enough context, and record the value.

## 4. Required artifacts
- `results/raw/*.csv` (per-request rows)
- `results/summary.csv` (aggregated per cell)
- `results/charts/`: latency vs concurrency, throughput vs concurrency, batching on/off bar chart, cache hit-rate/latency chart
- `results/gpu_*.csv` or a screenshot
- Metrics dashboard screenshot (Prometheus/Grafana or raw `/metrics`)
- `docs/ENV.md`

## 5. Interpreting results honestly
- Report tradeoffs (e.g. throughput rises with concurrency but p95 latency rises too).
- If batching helps less than expected, say so and give the likely reason.
- State limitations: single GPU, small model, synthetic prompts, in-memory cache.

## 6. Demo video script (60-90 s)
1. 10 s: architecture diagram.
2. 20 s: streaming response through the gateway in a terminal.
3. 25 s: run load test with 8 clients; show metrics (queue depth, TTFT) moving.
4. 15 s: show the throughput/latency chart and the batching comparison.
5. 10 s: repo and README.

## 7. Resume bullet templates (fill ONLY with measured values)
- Built an LLM serving gateway (FastAPI, llama.cpp) with bounded queueing, per-key rate limiting, response caching, SSE streaming and Prometheus metrics for a quantized `<model>` on a 6 GB GPU.
- Load-tested up to `<N>` concurrent clients: `<X>` tokens/sec aggregate throughput, p95 TTFT `<Y>` ms; enabling `<N>` parallel slots changed throughput by `<Z>%`.
- Added caching that cut repeated-request latency by `<W>%`; gateway overhead measured at `<V>` ms (p50). Documented reproducible benchmarks and limits in the repo.
