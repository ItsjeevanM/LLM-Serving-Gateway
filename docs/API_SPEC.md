# API Spec

Base URL: `http://localhost:8000`
Auth: `Authorization: Bearer <api-key>` on `/v1/*`.

## POST /v1/chat
Request:
```json
{
  "messages": [{"role": "user", "content": "Explain TCP in two sentences."}],
  "max_tokens": 128,
  "temperature": 0.0,
  "stream": false
}
```
Response (stream=false):
```json
{
  "content": "...",
  "usage": {"prompt_tokens": 0, "completion_tokens": 0},
  "cached": false,
  "latency_ms": 0
}
```
Response (stream=true): `text/event-stream`, one `data: {"delta": "..."}` per chunk, final `data: [DONE]`.

## Errors
| Status | Meaning |
|--------|---------|
| 401 | Missing/unknown API key |
| 422 | Invalid request body |
| 429 | Rate limit exceeded (include `Retry-After`) |
| 503 | Queue full (include `Retry-After`) |
| 504 | Upstream timeout |
| 502 | Upstream error |

Error body: `{"error": {"code": "queue_full", "message": "..."}}`

## GET /health
`{"status": "ok", "upstream": "ok"}` or `{"status": "degraded", "upstream": "down"}`.

## GET /metrics
Prometheus text format. Metric names are listed in `ARCHITECTURE.md`.

## Upstream (llama-server) endpoints used
- `POST /v1/chat/completions` (OpenAI-compatible)
- `GET /health`
> Verify exact request/response fields against the installed llama.cpp version (`llama-server --help` and the project README) before coding. Do not assume.
