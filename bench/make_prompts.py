"""Generate the fixed benchmark prompt set (bench/prompts.jsonl) deterministically.

Run once, commit the output, and do not regenerate after the first benchmark run
(see CLAUDE.md benchmark rules). Seed is fixed so the file is reproducible.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

SEED = 42
N = 50

TOPICS = [
    "TCP congestion control", "database indexing", "garbage collection", "the CAP theorem",
    "REST versus gRPC", "hash tables", "binary search trees", "OAuth 2.0", "Docker containers",
    "load balancing", "CPU caches", "virtual memory", "event loops", "message queues",
    "consistent hashing", "the Raft consensus algorithm", "DNS resolution", "TLS handshakes",
    "B-trees", "map-reduce",
]

SHORT = [
    "In one sentence, what is {t}?",
    "Give a two-sentence explanation of {t}.",
    "List three key facts about {t}.",
]
MEDIUM = [
    "Explain {t} to a second-year computer science student in a short paragraph.",
    "Describe one common mistake people make with {t} and how to avoid it.",
    "Compare {t} with a simpler alternative and state when each is a better choice.",
]
LONG = [
    "Write a detailed explanation of {t}. Cover the core idea, a concrete example, "
    "typical failure modes, and how you would test or monitor a system that depends on it.",
    "You are mentoring a junior backend engineer. Walk through {t} step by step, "
    "including trade-offs, performance considerations, and three interview-style questions with answers.",
]


def build() -> list[dict[str, str]]:
    rng = random.Random(SEED)
    prompts: list[dict[str, str]] = []
    for i in range(N):
        topic = rng.choice(TOPICS)
        bucket = rng.choices(["short", "medium", "long"], weights=[4, 4, 2])[0]
        template = rng.choice({"short": SHORT, "medium": MEDIUM, "long": LONG}[bucket])
        prompts.append({"id": f"p{i:02d}", "bucket": bucket, "prompt": template.format(t=topic)})
    return prompts


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "bench/prompts.jsonl")
    with out.open("w", encoding="utf-8") as f:
        for row in build():
            f.write(json.dumps(row) + "\n")
    print(f"wrote {N} prompts to {out}")
