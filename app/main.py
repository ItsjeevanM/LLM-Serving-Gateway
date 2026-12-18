"""FastAPI gateway in front of llama.cpp's llama-server."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable, Optional

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.background import BackgroundTask

from app import metrics
from app.auth import make_key_checker
from app.cache import ResponseCache
from app.config import Settings
from app.queue import AdmissionQueue, QueueFull, Slot
from app.ratelimit import RateLimiter
from app.schemas import ChatRequest, ChatResponse, GatewayError, Usage
from app.upstream import StreamChunk, UpstreamClient, UpstreamError, UpstreamTimeout

log = logging.getLogger("servelm")


def _sse(obj: dict[str, Any]) -> str:
    return f"data: {json.dumps(obj)}\n\n"


async def _safe_close(agen: Any) -> None:
    try:
        await agen.aclose()
    except Exception:  # closing must never mask the real outcome
        log.debug("event=agen_close_failed")


def create_app(
    settings: Optional[Settings] = None,
    upstream: Optional[Any] = None,
    clock: Callable[[], float] = time.monotonic,
) -> FastAPI:
    settings = settings or Settings()
    upstream = upstream or UpstreamClient(settings.upstream_url, settings.request_timeout_s)
    keys = settings.key_set
    limiter = RateLimiter(settings.rate_limit_rps, settings.rate_limit_burst, clock)
    cache = (
        ResponseCache(settings.cache_max_entries, settings.cache_ttl_s, clock)
        if settings.cache_enabled
        else None
    )
    queue = AdmissionQueue(settings.max_inflight, settings.max_queue, on_change=metrics.set_queue_gauges)
    check_key = make_key_checker(keys)
    timeout_s = settings.request_timeout_s

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if not keys:
            log.warning("event=no_api_keys_configured all_requests_will_get_401")
        yield
        await upstream.aclose()

    app = FastAPI(title="servelm", lifespan=lifespan)

    # ---- error handling -------------------------------------------------------------------
    @app.exception_handler(GatewayError)
    async def _gateway_error(_: Request, exc: GatewayError) -> JSONResponse:
        metrics.REQUESTS.labels(str(exc.status)).inc()
        headers = {"Retry-After": str(max(1, math.ceil(exc.retry_after)))} if exc.retry_after else None
        return JSONResponse(
            status_code=exc.status,
            content={"error": {"code": exc.code, "message": exc.message}},
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        metrics.REQUESTS.labels("422").inc()
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "invalid_request", "message": "Invalid request body"}},
        )

    # ---- helpers --------------------------------------------------------------------------
    async def _acquire() -> Slot:
        try:
            return await asyncio.wait_for(queue.acquire(), timeout=timeout_s)
        except QueueFull:
            raise GatewayError(503, "queue_full", "Server busy, try again shortly", retry_after=1)
        except asyncio.TimeoutError:
            raise GatewayError(504, "queue_timeout", "Timed out waiting for a free slot")

    async def _upstream_call(awaitable: Any) -> Any:
        try:
            return await asyncio.wait_for(awaitable, timeout=timeout_s)
        except (asyncio.TimeoutError, UpstreamTimeout):
            raise GatewayError(504, "upstream_timeout", "Upstream timed out")
        except UpstreamError as exc:
            log.warning("event=upstream_error detail=%s", exc)
            raise GatewayError(502, "upstream_error", "Upstream error")

    # ---- routes ---------------------------------------------------------------------------
    @app.post("/v1/chat")
    async def chat(req: ChatRequest, key: str = Depends(check_key)) -> Any:
        start = time.perf_counter()
        wait = limiter.check(key)
        if wait > 0:
            raise GatewayError(429, "rate_limited", "Rate limit exceeded", retry_after=wait)
        payload = req.model_dump(exclude={"stream"})
        if req.stream:
            return await _stream(payload, start)
        return await _complete(req, payload, start)

    async def _complete(req: ChatRequest, payload: dict[str, Any], start: float) -> ChatResponse:
        cache_key: Optional[str] = None
        if cache is not None and req.temperature == 0:
            cache_key = cache.make_key(payload)
            hit = cache.get(cache_key)
            if hit is not None:
                metrics.CACHE_HITS.inc()
                latency = time.perf_counter() - start
                metrics.REQUESTS.labels("200").inc()
                metrics.LATENCY.observe(latency)
                return ChatResponse(**hit, cached=True, latency_ms=latency * 1000)
            metrics.CACHE_MISSES.inc()

        slot = await _acquire()
        try:
            data = await _upstream_call(upstream.chat(payload))
        finally:
            slot.release()

        usage = Usage(
            prompt_tokens=int(data["usage"].get("prompt_tokens", 0)),
            completion_tokens=int(data["usage"].get("completion_tokens", 0)),
        )
        if cache is not None and cache_key is not None:
            cache.put(cache_key, {"content": data["content"], "usage": usage.model_dump()})
        latency = time.perf_counter() - start
        metrics.TOKENS.inc(usage.completion_tokens)
        metrics.REQUESTS.labels("200").inc()
        metrics.LATENCY.observe(latency)
        log.info("event=chat_done stream=false latency_ms=%.1f tokens=%d", latency * 1000, usage.completion_tokens)
        return ChatResponse(content=data["content"], usage=usage, cached=False, latency_ms=latency * 1000)

    async def _stream(payload: dict[str, Any], start: float) -> StreamingResponse:
        slot = await _acquire()
        agen = upstream.stream_chat(payload)

        async def _first() -> Optional[StreamChunk]:
            try:
                return await agen.__anext__()
            except StopAsyncIteration:
                return None

        try:
            first = await _upstream_call(_first())
        except BaseException:
            slot.release()
            await _safe_close(agen)
            raise

        metrics.TTFT.observe(time.perf_counter() - start)

        async def chunks() -> AsyncIterator[StreamChunk]:
            if first is not None:
                yield first
                async for c in agen:
                    yield c

        async def events() -> AsyncIterator[str]:
            status = "200"
            n_chunks = 0
            usage_tokens: Optional[int] = None
            try:
                async for c in chunks():
                    if c.usage and "completion_tokens" in c.usage:
                        usage_tokens = int(c.usage["completion_tokens"])
                    if c.delta:
                        n_chunks += 1
                        yield _sse({"delta": c.delta})
                yield "data: [DONE]\n\n"
            except (UpstreamError, UpstreamTimeout):
                status = "stream_error"
                yield _sse({"error": {"code": "upstream_error", "message": "Upstream error mid-stream"}})
            except (asyncio.CancelledError, GeneratorExit):
                status = "client_closed"
                raise
            finally:
                latency = time.perf_counter() - start
                # When upstream reports no usage, one streamed chunk is counted as ~1 token (approximate).
                metrics.TOKENS.inc(usage_tokens if usage_tokens is not None else n_chunks)
                metrics.REQUESTS.labels(status).inc()
                metrics.LATENCY.observe(latency)
                log.info("event=chat_done stream=true status=%s latency_ms=%.1f chunks=%d", status, latency * 1000, n_chunks)
                await _safe_close(agen)
                slot.release()

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            background=BackgroundTask(slot.release),  # backup in case the generator never starts
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        up = await upstream.health()
        return {"status": "ok" if up else "degraded", "upstream": "ok" if up else "down"}

    @app.get("/metrics")
    async def prometheus_metrics() -> Response:
        return Response(generate_latest(metrics.REGISTRY), media_type=CONTENT_TYPE_LATEST)

    return app


_app: Optional[FastAPI] = None


def __getattr__(name: str) -> Any:
    """Lazy module-level `app` so `uvicorn app.main:app` works without building it on import."""
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(name)
