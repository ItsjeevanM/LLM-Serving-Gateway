# 4-Day Build Plan

Rule: end every day with a commit, a working state, and updated notes. If a day slips, cut from the "cut order" at the bottom, never the benchmarks.

## Modules
| # | Module | Day |
|---|--------|-----|
| M1 | Environment + llama-server running | 1 |
| M2 | Gateway core: chat route, upstream client, streaming | 1 |
| M3 | Protection: queue, timeout, auth, rate limit | 2 |
| M4 | Observability: metrics, health | 2 |
| M5 | Cache | 2 |
| M6 | Tests | 2-3 |
| M7 | Benchmark harness + experiments | 3 |
| M8 | Docker + compose | 4 |
| M9 | README, charts, demo video, resume bullets | 4 |
| M10 | Quality check (optional) | 4 if time |

## Day 1: Running end to end (target: 6-8 h)
- [ ] M1: Download llama.cpp prebuilt release (CUDA build if it matches your driver) and a Qwen2.5 1.5B Instruct Q4 GGUF.
- [ ] M1: Run `llama-server` with GPU offload; confirm `/health` and a manual chat request work. Record baseline single-request tokens/sec.
- [ ] M1: Save the exact launch command in `scripts/` and the versions (llama.cpp build, model file, driver) in `docs/ENV.md`.
- [ ] M2: Create repo skeleton from `ARCHITECTURE.md`. Add `config.py`, `schemas.py`, `upstream.py`.
- [ ] M2: Implement `POST /v1/chat` non-streaming, then streaming SSE.
- [ ] Commit. Exit check: curl returns a streamed answer through the gateway.

## Day 2: Make it a service (target: 6-8 h)
- [ ] M3: `auth.py` static API keys from config.
- [ ] M3: `ratelimit.py` token bucket per key.
- [ ] M3: `queue.py` bounded queue + semaphore; map to 503/504.
- [ ] M4: `metrics.py` with the exact metric names from `ARCHITECTURE.md`; `/metrics`, `/health`.
- [ ] M5: `cache.py` LRU + TTL, exact match, only temp=0 non-stream.
- [ ] M6: unit tests for ratelimit, queue, cache.
- [ ] Commit. Exit check: hammer with 20 parallel curls; see 429/503 behave and metrics move.

## Day 3: Benchmarks (the most important day)
- [ ] M6: API tests with a fake upstream (no GPU needed).
- [ ] M7: Fixed `prompts.jsonl` (e.g. 50 prompts, mixed short/long, seeded). Commit it.
- [ ] M7: `load_test.py` async client: records per-request TTFT, total latency, output tokens, status.
- [ ] M7: Run the matrix in `EVALUATION.md` (concurrency 1/2/4/8/16; parallel slots 1 vs 4; cache on/off; direct-to-llama-server vs via gateway). 3 repetitions each, after a warm-up.
- [ ] M7: Capture GPU stats (`nvidia-smi` sampled during runs).
- [ ] Save all raw CSVs in `results/`. Generate charts with `plot.py`.
- [ ] Commit. Exit check: every cell of the matrix has data.

## Day 4: Package it (target: 6-8 h)
- [ ] M8: Dockerfile + compose (gateway + prometheus; llama-server may run on host).
- [ ] M9: README from `README_TEMPLATE.md` using real numbers only.
- [ ] M9: Record the 60-90 s demo (see script in `EVALUATION.md`).
- [ ] M9: Write 3 resume bullets from real results; add repo link to resume.
- [ ] M10 (optional): Q4 vs Q8 quality check on 30 prompts.
- [ ] Final check: fresh clone, follow README, it runs.

## Cut order if behind
1. M10 quality check
2. M8 Docker/compose (keep a plain run script)
3. M5 cache (drop the cache-on/off row from the matrix and README)
Never cut: M3, M4, M7.

## Daily routine
- Start: read `CLAUDE.md`, `PLAN.md`; state today's goal.
- During: one module at a time; run tests after each.
- End: commit, tick the checklist, note blockers in `docs/NOTES.md`.
