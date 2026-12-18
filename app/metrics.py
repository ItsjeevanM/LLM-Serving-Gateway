"""Prometheus metrics. Names are fixed by docs/ARCHITECTURE.md.

prometheus_client appends `_total` to counters, so `servelm_requests` is exposed as
`servelm_requests_total`.
"""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

REGISTRY = CollectorRegistry()

REQUESTS = Counter("servelm_requests", "Requests by final status", ["status"], registry=REGISTRY)
QUEUE_DEPTH = Gauge("servelm_queue_depth", "Requests waiting for a slot", registry=REGISTRY)
INFLIGHT = Gauge("servelm_inflight", "Requests currently running upstream", registry=REGISTRY)

_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120)
TTFT = Histogram("servelm_ttft_seconds", "Time to first token", buckets=_BUCKETS, registry=REGISTRY)
LATENCY = Histogram(
    "servelm_request_latency_seconds", "End-to-end request latency", buckets=_BUCKETS, registry=REGISTRY
)
TOKENS = Counter("servelm_tokens_generated", "Completion tokens generated", registry=REGISTRY)
CACHE_HITS = Counter("servelm_cache_hits", "Response cache hits", registry=REGISTRY)
CACHE_MISSES = Counter("servelm_cache_misses", "Response cache misses", registry=REGISTRY)


def set_queue_gauges(waiting: int, inflight: int) -> None:
    QUEUE_DEPTH.set(waiting)
    INFLIGHT.set(inflight)
