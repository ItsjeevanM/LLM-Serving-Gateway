# CLAUDE.md: Rules for AI coding assistants on this repo

Read this file, `PRD.md`, `ARCHITECTURE.md`, `API_SPEC.md`, and `PLAN.md` before writing code. These are the source of truth.

## Project in one line
FastAPI gateway in front of llama.cpp `llama-server`, with queueing, rate limiting, caching, streaming, metrics, and a benchmark harness. We do not write an inference engine.

## Anti-hallucination rules
1. **Never invent APIs, flags, or fields.** For llama.cpp flags, run `llama-server --help` and read the output. For llama-server's HTTP response shape, make a real request and inspect the real JSON before writing parsing code. For libraries (FastAPI, httpx, prometheus_client, pydantic), check the installed version (`pip show`) and the official docs; if unsure, say "I am not sure" and write a tiny test script to confirm.
2. **Never fabricate results.** Do not write benchmark numbers, latencies, or metrics into any doc, README, or resume text unless they come from a CSV in `results/`. Placeholders must be literally `TODO(measure)`.
3. **Do not add dependencies** not already in `requirements.txt` without asking and stating why. Pin versions.
4. **Do not change names** of metrics, endpoints, env vars, or file layout defined in the docs. If a change is needed, propose it and update the docs in the same change.
5. **Stay in scope.** Implement only the module requested. No unrequested refactors, no extra features, no "improvements" outside the current PLAN item.
6. **One module at a time.** After each module: run its tests, show the output, then stop.
7. **Say what you did not verify.** End each task with: what was run, what passed, what was not tested.
8. **Ask instead of guessing** when a requirement is ambiguous. List the options.

## Coding standards
- Python 3.11+, type hints on all functions, `async` for I/O.
- Config only via `config.py` (env vars / YAML). No hardcoded paths, ports, keys, or model names in code.
- Small functions; no global mutable state except metrics objects and clearly documented in-memory stores.
- Errors map to the status codes in `API_SPEC.md`; never leak stack traces to clients.
- Log with the `logging` module (structured key=value). No `print` in app code.
- Streaming code must handle client disconnects and release queue slots in `finally`.

## Testing rules
- Every new module gets unit tests in `tests/`.
- API tests use a fake upstream; they must not require a GPU.
- Tests must be deterministic (seed anything random, no sleeps longer than 1 s; use fake clocks for rate limiter).
- Do not weaken or delete a failing test to make it pass; explain the failure.

## Benchmark rules
- Fixed seeded prompt set in `bench/prompts.jsonl`. Do not change it after the first run.
- Always warm up first, then 3 repetitions per cell; report median and spread.
- Record environment (GPU, driver, llama.cpp build, model file, flags, git commit) with every run.
- Raw CSVs are committed. Charts are generated from CSVs only, never hand-edited.

## Git rules
- Small commits, message format: `M3: add token-bucket rate limiter`.
- No secrets, no model files, no `.gguf` in git (use `.gitignore`).

## Definition of done (per module)
Code + tests passing + docs updated if behavior changed + checklist item ticked in `PLAN.md`.

## When stuck
Stop after 2 failed attempts at the same problem. Write the error, what was tried, and 2-3 hypotheses to `docs/NOTES.md`, then ask.
