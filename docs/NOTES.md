# Notes

## UNVERIFIED assumptions (resolve on Day 1 with a real llama-server)
1. `app/upstream.py` assumes OpenAI-style responses from `POST /v1/chat/completions`:
   non-stream `choices[0].message.content` + `usage.{prompt_tokens,completion_tokens}`;
   stream lines `data: {...}` with `choices[0].delta.content`, ending in `data: [DONE]`.
   Check with a real request (`curl`) and fix `upstream.py` if the shape differs.
2. Streaming token counts: if the upstream sends no `usage` in the stream, the gateway counts one
   streamed chunk as about one token. Check whether llama-server sends one token per chunk.
3. `scripts/run_llama_server.*` flags (`-m -c -np -ngl --host --port`) come from general knowledge.
   Confirm with `llama-server --help`. Continuous batching is not passed explicitly; check your
   build's default.
4. `/health` on llama-server returns HTTP 200 when ready: confirm.
5. Dockerfile / docker-compose were written but not built or run in the authoring environment.

## Deviations from the original docs (apply to ARCHITECTURE.md layout)
- Added `bench/__init__.py` (so `python -m bench.run_matrix` works) and `bench/make_prompts.py`
  (deterministic prompt generator, seed 42).
- Added `scripts/sample_gpu.sh` and `scripts/run_llama_server.ps1/.sh`.
- `GatewayError` lives in `app/schemas.py` (no separate errors module).
- `app.main:app` is created lazily via module `__getattr__`; tests use `create_app()`.
- `requirements.in` holds unpinned top-level deps; `requirements.txt` holds pinned versions.
- Queue wait is bounded by `SERVELM_REQUEST_TIMEOUT_S` and maps to 504 `queue_timeout`.
- Extra status labels on `servelm_requests_total`: `stream_error`, `client_closed`.

## Known limitations
- Streaming responses that fail mid-stream are already HTTP 200; they emit an SSE error event instead.
- A streaming request whose client disconnects before the response starts is covered by a
  background release; this path is not covered by an automated test.
- Cache and rate limiter are in-memory and per-process.

## Benchmark caveats found while smoke-testing the harness (against a mock, not a real model)
- E3 (cache): the gateway cache persists across repetitions, so rep 2+ is nearly all hits. Restart the
  gateway between cache_on / cache_off runs, and report rep 1 (cold) and later reps (warm) separately.
- E3 must use `--no-stream` with `--temperature 0`: streaming requests are never cached.
- Throughput for streaming runs is approximate (chunks counted as tokens); non-stream runs use `usage`.
- No benchmark numbers exist in this repo yet. `results/` is empty on purpose.
