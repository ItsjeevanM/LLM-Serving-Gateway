# PRD: LLM Serving Gateway (working name: `servelm`)

## 1. Summary
A production-style serving layer for a small open-source LLM. A FastAPI gateway sits in front of `llama.cpp`'s `llama-server` and adds queueing, rate limiting, caching, streaming, and observability. The project is benchmarked under concurrent load and every claim is backed by recorded numbers.

**Honest scope statement:** We do NOT write an inference engine. We build the serving gateway and measure the whole system. Resume wording must reflect this.

## 2. Goals
1. Serve a quantized 1.5B-3B model on a 6 GB GPU through an OpenAI-style chat API with token streaming.
2. Protect the backend with a bounded queue, concurrency limit, timeouts, and per-key rate limiting.
3. Expose metrics: request count, queue depth, time to first token (TTFT), tokens/sec, latency.
4. Produce reproducible benchmarks (CSV + charts) comparing concurrency levels, batching on/off, and cache on/off.
5. Ship a reproducible repo: one-command run, README with results, 60-90 s demo video.

## 3. Non-Goals
- Writing CUDA kernels or our own batching engine.
- Multi-GPU, multi-node, autoscaling, Kubernetes.
- Fine-tuning (separate future project).
- A frontend UI beyond a minimal demo (curl/CLI is enough).
- Auth beyond static API keys.

## 4. Users
- Primary: recruiters/interviewers reading the repo and README (30-second skim, then a deep-dive).
- Secondary: the author, as a base for later projects (fine-tuned model serving, eval harness).

## 5. Functional Requirements
| ID | Requirement | Priority |
|----|-------------|----------|
| F1 | `POST /v1/chat` accepts messages, returns full response | Must |
| F2 | Same endpoint streams tokens via SSE when `stream=true` | Must |
| F3 | Bounded request queue + max concurrent upstream requests (configurable) | Must |
| F4 | Request timeout and clean error responses (429, 503, 504) | Must |
| F5 | Per-API-key rate limiting | Must |
| F6 | `GET /metrics` in Prometheus format | Must |
| F7 | `GET /health` (gateway + upstream status) | Must |
| F8 | Exact-match response cache for non-streaming requests with temperature 0 | Should |
| F9 | Dockerfile + docker-compose (gateway + prometheus) | Should |
| F10 | Quant quality check (Q4 vs Q8 on 30 prompts) | Could |

## 6. Non-Functional Requirements
- Gateway overhead: p50 added latency < 20 ms vs hitting `llama-server` directly (measured).
- No crash or deadlock at 16 concurrent clients for 5 minutes.
- All config via environment variables / one YAML file. No hardcoded paths.
- Python 3.11+, type hints, tests for queue, rate limiter, cache.

## 7. Success Criteria
See `EVALUATION.md`. The project is "done" only when every Must item passes and benchmark artifacts are committed.

## 8. Risks
| Risk | Mitigation |
|------|-----------|
| llama.cpp build/CUDA trouble on Windows | Use prebuilt release binaries; fall back to CPU or WSL2 if needed; budget 2 hours on Day 1 |
| 6 GB VRAM too small with parallel slots | Use 1.5B Q4, reduce context (`-c`), reduce `--parallel` |
| Results look unimpressive | Report honestly; show the batching/caching deltas and the tradeoffs |
| Time overrun | Cut order: F10, then F9, then F8. Never cut benchmarks |
