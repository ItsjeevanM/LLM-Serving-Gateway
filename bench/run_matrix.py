"""Run one experiment cell-set and append results to results/summary.csv.

llama-server and the gateway are started/restarted by you between experiments (for example
`--parallel 1` vs `--parallel 4`, or cache on vs off). Describe the setup with --label and
--server-flags so every row is traceable. See docs/EVALUATION.md for the matrix.

Examples (run from the repo root):
  python -m bench.run_matrix --exp E1 --label parallel4 --concurrency 1,2,4,8,16 --api-key KEY
  python -m bench.run_matrix --exp E2 --label parallel1 --concurrency 8 --api-key KEY
  python -m bench.run_matrix --exp E3 --label cache_on --no-stream --prompt-limit 10 --prompt-repeats 5 --api-key KEY
  python -m bench.run_matrix --exp E4 --target direct --url http://127.0.0.1:8080 --label direct --concurrency 1
  python -m bench.run_matrix --exp E5 --label soak --concurrency 16 --duration 300 --api-key KEY
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

from bench.load_test import load_prompts, run_load, summarize, write_raw

SUMMARY_FIELDS = [
    "timestamp", "exp", "label", "target", "stream", "concurrency", "rep", "n_ok", "n_err", "wall_s",
    "throughput_tok_s", "ttft_p50", "ttft_p95", "lat_p50", "lat_p95", "lat_p99",
]


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def capture_env(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "exp": args.exp,
        "label": args.label,
        "git_commit": _run(["git", "rev-parse", "--short", "HEAD"]) or "unknown",
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "nvidia_smi": _run([
            "nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader",
        ]) or "not available",
        "server_flags": args.server_flags or "NOT RECORDED - pass --server-flags",
        "model": args.model or "NOT RECORDED - pass --model",
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "stream": not args.no_stream,
        "prompts_file": args.prompts,
        "prompt_limit": args.prompt_limit,
        "prompt_repeats": args.prompt_repeats,
    }


def append_summary(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in SUMMARY_FIELDS})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exp", required=True, help="Experiment id, e.g. E1")
    ap.add_argument("--label", required=True, help="Setup label, e.g. parallel4 or cache_on")
    ap.add_argument("--target", choices=["gateway", "direct"], default="gateway")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--api-key", default="")
    ap.add_argument("--prompts", default="bench/prompts.jsonl")
    ap.add_argument("--prompt-limit", type=int, default=None)
    ap.add_argument("--prompt-repeats", type=int, default=1)
    ap.add_argument("--concurrency", default="1", help="Comma-separated, e.g. 1,2,4,8,16")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--warmup", type=int, default=5)
    ap.add_argument("--duration", type=float, default=None, help="Soak mode: seconds per rep (1 rep recommended)")
    ap.add_argument("--max-tokens", type=int, default=128)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--no-stream", action="store_true")
    ap.add_argument("--server-flags", default="", help="Exact llama-server flags used (recorded)")
    ap.add_argument("--model", default="", help="Model file name + quant (recorded)")
    ap.add_argument("--results-dir", default="results")
    args = ap.parse_args()

    results = Path(args.results_dir)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    env = capture_env(args)
    (results).mkdir(parents=True, exist_ok=True)
    (results / f"env_{args.exp}_{args.label}_{stamp}.json").write_text(json.dumps(env, indent=2), encoding="utf-8")

    cfg = {
        "target": args.target, "base_url": args.url, "api_key": args.api_key,
        "max_tokens": args.max_tokens, "temperature": args.temperature, "stream": not args.no_stream,
    }
    prompts = load_prompts(args.prompts, args.prompt_limit, args.prompt_repeats)
    if not prompts:
        sys.exit("no prompts loaded")

    if args.warmup > 0:
        print(f"warm-up: {args.warmup} requests")
        asyncio.run(run_load(cfg, load_prompts(args.prompts, args.warmup), concurrency=1))

    for conc in [int(c) for c in args.concurrency.split(",")]:
        for rep in range(1, args.reps + 1):
            rows, wall = asyncio.run(run_load(cfg, prompts, conc, duration_s=args.duration))
            raw = results / "raw" / f"{args.exp}_{args.label}_c{conc}_rep{rep}_{stamp}.csv"
            write_raw(raw, rows)
            summary = summarize(rows, wall)
            append_summary(results / "summary.csv", {
                "timestamp": env["timestamp"], "exp": args.exp, "label": args.label, "target": args.target,
                "stream": int(not args.no_stream), "concurrency": conc, "rep": rep, **summary,
            })
            print(f"{args.exp}/{args.label} c={conc} rep={rep}: {json.dumps(summary)}")


if __name__ == "__main__":
    main()
