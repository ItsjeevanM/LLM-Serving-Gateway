"""Async load generator. Works against the gateway or directly against llama-server.

Streaming mode records time to first token (TTFT). Output "tokens" in streaming mode are
counted as non-empty streamed chunks, which approximates tokens (llama-server normally sends
one token per chunk, but verify this on your build). Non-streaming mode uses the `usage` field.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import time
from pathlib import Path
from typing import Any, Optional

import httpx

RAW_FIELDS = [
    "prompt_id", "status", "ok", "ttft_s", "latency_s", "out_tokens_approx", "tok_per_s", "error",
]


def load_prompts(path: str, limit: Optional[int] = None, repeats: int = 1) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if limit:
        rows = rows[:limit]
    return rows * repeats


def percentile(values: list[float], p: float) -> Optional[float]:
    """Nearest-rank percentile; None for an empty list."""
    if not values:
        return None
    s = sorted(values)
    idx = max(0, math.ceil(p / 100.0 * len(s)) - 1)
    return s[idx]


def _endpoint(target: str) -> str:
    return "/v1/chat" if target == "gateway" else "/v1/chat/completions"


def _delta_from_line(target: str, data: str) -> str:
    obj = json.loads(data)
    if target == "gateway":
        return obj.get("delta", "") or ""
    choices = obj.get("choices") or [{}]
    return (choices[0].get("delta") or {}).get("content") or ""


async def one_request(
    client: httpx.AsyncClient,
    cfg: dict[str, Any],
    prompt: dict[str, Any],
) -> dict[str, Any]:
    body = {
        "messages": [{"role": "user", "content": prompt["prompt"]}],
        "max_tokens": cfg["max_tokens"],
        "temperature": cfg["temperature"],
        "stream": cfg["stream"],
    }
    headers = {"Authorization": f"Bearer {cfg['api_key']}"} if cfg.get("api_key") else {}
    url = _endpoint(cfg["target"])
    t0 = time.perf_counter()
    row: dict[str, Any] = {"prompt_id": prompt["id"], "status": 0, "ok": 0, "ttft_s": "", "error": ""}
    tokens = 0
    try:
        if cfg["stream"]:
            async with client.stream("POST", url, json=body, headers=headers) as r:
                row["status"] = r.status_code
                if r.status_code != 200:
                    await r.aread()
                    row["error"] = f"http_{r.status_code}"
                else:
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        delta = _delta_from_line(cfg["target"], data)
                        if delta:
                            if tokens == 0:
                                row["ttft_s"] = time.perf_counter() - t0
                            tokens += 1
                    row["ok"] = 1
        else:
            r = await client.post(url, json=body, headers=headers)
            row["status"] = r.status_code
            if r.status_code != 200:
                row["error"] = f"http_{r.status_code}"
            else:
                usage = r.json().get("usage") or {}
                tokens = int(usage.get("completion_tokens", 0))
                row["ok"] = 1
    except httpx.HTTPError as exc:
        row["error"] = type(exc).__name__
    latency = time.perf_counter() - t0
    row["latency_s"] = latency
    row["out_tokens_approx"] = tokens
    row["tok_per_s"] = (tokens / latency) if (row["ok"] and latency > 0) else ""
    return row


async def run_load(
    cfg: dict[str, Any],
    prompts: list[dict[str, Any]],
    concurrency: int,
    duration_s: Optional[float] = None,
) -> tuple[list[dict[str, Any]], float]:
    """Run `prompts` with `concurrency` workers. With duration_s, cycle prompts until time is up."""
    rows: list[dict[str, Any]] = []
    queue: "asyncio.Queue[dict[str, Any]]" = asyncio.Queue()
    for p in prompts:
        queue.put_nowait(p)
    deadline = (time.perf_counter() + duration_s) if duration_s else None
    counter = {"i": 0}

    limits = httpx.Limits(max_connections=concurrency + 4, max_keepalive_connections=concurrency + 4)
    async with httpx.AsyncClient(
        base_url=cfg["base_url"], timeout=httpx.Timeout(300.0, connect=10.0), limits=limits
    ) as client:

        async def worker() -> None:
            while True:
                if deadline is not None:
                    if time.perf_counter() >= deadline:
                        return
                    prompt = prompts[counter["i"] % len(prompts)]
                    counter["i"] += 1
                else:
                    try:
                        prompt = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        return
                rows.append(await one_request(client, cfg, prompt))

        t0 = time.perf_counter()
        await asyncio.gather(*[worker() for _ in range(concurrency)])
        wall = time.perf_counter() - t0
    return rows, wall


def summarize(rows: list[dict[str, Any]], wall_s: float) -> dict[str, Any]:
    ok = [r for r in rows if r["ok"]]
    ttft = [float(r["ttft_s"]) for r in ok if r["ttft_s"] != ""]
    lat = [float(r["latency_s"]) for r in ok]
    tokens = sum(int(r["out_tokens_approx"]) for r in ok)
    return {
        "n_ok": len(ok),
        "n_err": len(rows) - len(ok),
        "wall_s": round(wall_s, 4),
        "throughput_tok_s": round(tokens / wall_s, 3) if wall_s > 0 else "",
        "ttft_p50": _r(percentile(ttft, 50)),
        "ttft_p95": _r(percentile(ttft, 95)),
        "lat_p50": _r(percentile(lat, 50)),
        "lat_p95": _r(percentile(lat, 95)),
        "lat_p99": _r(percentile(lat, 99)),
    }


def _r(v: Optional[float]) -> Any:
    return round(v, 5) if v is not None else ""


def write_raw(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=RAW_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in RAW_FIELDS})


def main() -> None:
    ap = argparse.ArgumentParser(description="Single load-test run (use bench.run_matrix for experiments).")
    ap.add_argument("--target", choices=["gateway", "direct"], default="gateway")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--api-key", default="")
    ap.add_argument("--prompts", default="bench/prompts.jsonl")
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--max-tokens", type=int, default=128)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--no-stream", action="store_true")
    ap.add_argument("--out", default="results/raw/adhoc.csv")
    args = ap.parse_args()

    cfg = {
        "target": args.target, "base_url": args.url, "api_key": args.api_key,
        "max_tokens": args.max_tokens, "temperature": args.temperature, "stream": not args.no_stream,
    }
    rows, wall = asyncio.run(run_load(cfg, load_prompts(args.prompts), args.concurrency))
    write_raw(Path(args.out), rows)
    print(json.dumps(summarize(rows, wall), indent=2))


if __name__ == "__main__":
    main()
