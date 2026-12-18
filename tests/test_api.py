"""API tests against a fake upstream. No GPU or llama-server required."""

import asyncio
import json
from typing import Any, AsyncIterator, Optional

import httpx
import pytest

from app import metrics
from app.config import Settings
from app.main import create_app
from app.upstream import StreamChunk, UpstreamError

KEY = "test-key"
HEADERS = {"Authorization": f"Bearer {KEY}"}
BODY = {"messages": [{"role": "user", "content": "hi"}], "max_tokens": 16, "temperature": 0.0}


class FakeUpstream:
    def __init__(self) -> None:
        self.calls = 0
        self.delay = 0.0
        self.fail: Optional[Exception] = None
        self.gate: Optional[asyncio.Event] = None
        self.up = True
        self.stream_fail_after: Optional[int] = None
        self.pieces = ["Hel", "lo", " world"]

    async def chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        if self.gate is not None:
            await self.gate.wait()
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail is not None:
            raise self.fail
        return {"content": "Hello world", "usage": {"prompt_tokens": 5, "completion_tokens": 3}}

    async def stream_chat(self, payload: dict[str, Any]) -> AsyncIterator[StreamChunk]:
        self.calls += 1
        if self.fail is not None:
            raise self.fail
        for i, piece in enumerate(self.pieces):
            if self.stream_fail_after is not None and i >= self.stream_fail_after:
                raise UpstreamError("boom")
            yield StreamChunk(delta=piece)

    async def health(self) -> bool:
        return self.up

    async def aclose(self) -> None:
        return None


def make(fake: FakeUpstream, **overrides: Any) -> httpx.AsyncClient:
    params: dict[str, Any] = dict(
        api_keys=KEY,
        rate_limit_rps=1000.0,
        rate_limit_burst=1000,
        max_inflight=2,
        max_queue=4,
        request_timeout_s=5.0,
        cache_enabled=True,
    )
    params.update(overrides)
    app = create_app(Settings(**params), upstream=fake)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def wait_until(pred, tries: int = 200) -> None:
    for _ in range(tries):
        if pred():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


async def test_missing_key_is_401():
    async with make(FakeUpstream()) as c:
        r = await c.post("/v1/chat", json=BODY)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


async def test_wrong_key_is_401():
    async with make(FakeUpstream()) as c:
        r = await c.post("/v1/chat", json=BODY, headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


async def test_invalid_body_is_422():
    async with make(FakeUpstream()) as c:
        r = await c.post("/v1/chat", json={"messages": []}, headers=HEADERS)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


async def test_non_stream_ok():
    async with make(FakeUpstream()) as c:
        r = await c.post("/v1/chat", json=BODY, headers=HEADERS)
    assert r.status_code == 200
    data = r.json()
    assert data["content"] == "Hello world"
    assert data["usage"] == {"prompt_tokens": 5, "completion_tokens": 3}
    assert data["cached"] is False
    assert data["latency_ms"] >= 0


async def test_stream_ok():
    async with make(FakeUpstream()) as c:
        r = await c.post("/v1/chat", json={**BODY, "stream": True}, headers=HEADERS)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    lines = [ln for ln in r.text.split("\n\n") if ln]
    assert lines[-1] == "data: [DONE]"
    deltas = [json.loads(ln[len("data: "):])["delta"] for ln in lines[:-1]]
    assert "".join(deltas) == "Hello world"


async def test_rate_limit_429_with_retry_after():
    async with make(FakeUpstream(), rate_limit_rps=0.001, rate_limit_burst=2) as c:
        codes = [(await c.post("/v1/chat", json=BODY, headers=HEADERS)).status_code for _ in range(2)]
        r = await c.post("/v1/chat", json=BODY, headers=HEADERS)
    assert codes == [200, 200]
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert r.json()["error"]["code"] == "rate_limited"


async def test_queue_full_503_and_slot_recovers():
    fake = FakeUpstream()
    fake.gate = asyncio.Event()
    async with make(fake, max_inflight=1, max_queue=0, cache_enabled=False) as c:
        first = asyncio.create_task(c.post("/v1/chat", json=BODY, headers=HEADERS))
        await wait_until(lambda: fake.calls == 1)
        r = await c.post("/v1/chat", json=BODY, headers=HEADERS)
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "queue_full"
        assert "retry-after" in r.headers
        fake.gate.set()
        assert (await first).status_code == 200
    assert metrics.INFLIGHT._value.get() == 0
    assert metrics.QUEUE_DEPTH._value.get() == 0


async def test_upstream_timeout_504_releases_slot():
    fake = FakeUpstream()
    fake.delay = 1.0
    async with make(fake, request_timeout_s=0.05, cache_enabled=False) as c:
        r = await c.post("/v1/chat", json=BODY, headers=HEADERS)
    assert r.status_code == 504
    assert r.json()["error"]["code"] == "upstream_timeout"
    assert metrics.INFLIGHT._value.get() == 0


async def test_upstream_error_502():
    fake = FakeUpstream()
    fake.fail = UpstreamError("bad")
    async with make(fake, cache_enabled=False) as c:
        r = await c.post("/v1/chat", json=BODY, headers=HEADERS)
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "upstream_error"
    assert metrics.INFLIGHT._value.get() == 0


async def test_stream_upstream_error_before_first_chunk_is_502():
    fake = FakeUpstream()
    fake.fail = UpstreamError("bad")
    async with make(fake) as c:
        r = await c.post("/v1/chat", json={**BODY, "stream": True}, headers=HEADERS)
    assert r.status_code == 502
    assert metrics.INFLIGHT._value.get() == 0


async def test_stream_error_mid_stream_emits_error_event_and_releases_slot():
    fake = FakeUpstream()
    fake.stream_fail_after = 1
    async with make(fake) as c:
        r = await c.post("/v1/chat", json={**BODY, "stream": True}, headers=HEADERS)
    assert r.status_code == 200
    assert '"error"' in r.text
    assert "[DONE]" not in r.text
    assert metrics.INFLIGHT._value.get() == 0


async def test_cache_hit_for_temperature_zero():
    fake = FakeUpstream()
    async with make(fake) as c:
        r1 = await c.post("/v1/chat", json=BODY, headers=HEADERS)
        r2 = await c.post("/v1/chat", json=BODY, headers=HEADERS)
    assert r1.json()["cached"] is False
    assert r2.json()["cached"] is True
    assert r2.json()["content"] == "Hello world"
    assert fake.calls == 1


async def test_no_cache_for_nonzero_temperature():
    fake = FakeUpstream()
    async with make(fake) as c:
        body = {**BODY, "temperature": 0.7}
        await c.post("/v1/chat", json=body, headers=HEADERS)
        r2 = await c.post("/v1/chat", json=body, headers=HEADERS)
    assert r2.json()["cached"] is False
    assert fake.calls == 2


async def test_cache_can_be_disabled():
    fake = FakeUpstream()
    async with make(fake, cache_enabled=False) as c:
        await c.post("/v1/chat", json=BODY, headers=HEADERS)
        r2 = await c.post("/v1/chat", json=BODY, headers=HEADERS)
    assert r2.json()["cached"] is False
    assert fake.calls == 2


async def test_health_ok_and_degraded():
    fake = FakeUpstream()
    async with make(fake) as c:
        assert (await c.get("/health")).json() == {"status": "ok", "upstream": "ok"}
        fake.up = False
        assert (await c.get("/health")).json() == {"status": "degraded", "upstream": "down"}


async def test_metrics_exposes_required_names():
    async with make(FakeUpstream()) as c:
        await c.post("/v1/chat", json=BODY, headers=HEADERS)
        await c.post("/v1/chat", json={**BODY, "stream": True}, headers=HEADERS)
        text = (await c.get("/metrics")).text
    for name in [
        "servelm_requests_total",
        "servelm_queue_depth",
        "servelm_inflight",
        "servelm_ttft_seconds",
        "servelm_request_latency_seconds",
        "servelm_tokens_generated_total",
        "servelm_cache_hits_total",
        "servelm_cache_misses_total",
    ]:
        assert name in text, name
