"""Make charts from results/summary.csv only (never hand-edited). Usage: python -m bench.plot"""

from __future__ import annotations

import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SUMMARY = Path("results/summary.csv")
OUT = Path("results/charts")
METRICS = ["throughput_tok_s", "ttft_p50", "ttft_p95", "lat_p50", "lat_p95", "lat_p99"]


def load() -> list[dict[str, Any]]:
    if not SUMMARY.exists():
        sys.exit(f"{SUMMARY} not found - run bench.run_matrix first")
    with SUMMARY.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def med(rows: list[dict[str, Any]], key: str) -> float | None:
    vals = [float(r[key]) for r in rows if r.get(key) not in ("", None)]
    return statistics.median(vals) if vals else None


def spread(rows: list[dict[str, Any]], key: str) -> tuple[float, float] | None:
    vals = [float(r[key]) for r in rows if r.get(key) not in ("", None)]
    return (min(vals), max(vals)) if vals else None


def group(rows: list[dict[str, Any]], *keys: str) -> dict[tuple, list[dict[str, Any]]]:
    g: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        g[tuple(r[k] for k in keys)].append(r)
    return g


def line_vs_concurrency(rows: list[dict[str, Any]], exp: str, metrics: list[str], ylabel: str, fname: str) -> None:
    sel = [r for r in rows if r["exp"] == exp]
    if not sel:
        return
    fig, ax = plt.subplots(figsize=(7, 4.2))
    by_conc = group(sel, "concurrency")
    xs = sorted(int(k[0]) for k in by_conc)
    for m in metrics:
        ys = [med(by_conc[(str(x),)], m) for x in xs]
        pts = [(x, y) for x, y in zip(xs, ys) if y is not None]
        if pts:
            ax.plot(*zip(*pts), marker="o", label=m)
    ax.set_xlabel("Concurrent clients")
    ax.set_ylabel(ylabel)
    ax.set_title(f"{exp}: {ylabel} vs concurrency (median of reps)")
    ax.set_xticks(xs)
    ax.grid(alpha=0.3)
    ax.legend()
    OUT.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT / fname, dpi=150)
    plt.close(fig)


def bars_by_label(rows: list[dict[str, Any]], exp: str, metric: str, ylabel: str, fname: str) -> None:
    sel = [r for r in rows if r["exp"] == exp]
    if not sel:
        return
    by_label = group(sel, "label")
    labels = sorted(k[0] for k in by_label)
    vals = [med(by_label[(lab,)], metric) for lab in labels]
    spreads = [spread(by_label[(lab,)], metric) for lab in labels]
    fig, ax = plt.subplots(figsize=(6, 4.2))
    xs = list(range(len(labels)))
    heights = [v if v is not None else 0 for v in vals]
    ax.bar(xs, heights)
    for x, v, sp in zip(xs, vals, spreads):
        if v is not None and sp is not None:
            ax.errorbar(x, v, yerr=[[v - sp[0]], [sp[1] - v]], color="black", capsize=4)
    ax.set_xticks(xs)
    ax.set_xticklabels(labels)
    ax.set_ylabel(ylabel)
    ax.set_title(f"{exp}: {ylabel} (median, bars = min-max)")
    ax.grid(axis="y", alpha=0.3)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT / fname, dpi=150)
    plt.close(fig)


def main() -> None:
    rows = load()
    line_vs_concurrency(rows, "E1", ["lat_p50", "lat_p95", "ttft_p95"], "seconds", "e1_latency_vs_concurrency.png")
    line_vs_concurrency(rows, "E1", ["throughput_tok_s"], "output tokens/s (approx)", "e1_throughput_vs_concurrency.png")
    bars_by_label(rows, "E2", "throughput_tok_s", "output tokens/s (approx)", "e2_batching_throughput.png")
    bars_by_label(rows, "E3", "lat_p50", "p50 latency (s)", "e3_cache_latency.png")
    bars_by_label(rows, "E4", "lat_p50", "p50 latency (s)", "e4_gateway_overhead.png")
    print(f"charts written to {OUT}/ (only experiments present in {SUMMARY} are plotted)")


if __name__ == "__main__":
    main()
