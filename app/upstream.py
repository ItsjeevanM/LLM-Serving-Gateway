"""Async client for llama.cpp's llama-server (OpenAI-compatible endpoints).

ASSUMPTION (see docs/NOTES.md): the response shapes below follow the standard OpenAI chat
format. They have NOT yet been verified against a real llama-server build. Verify on Day 1.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, AsyncIterator, Optional

import httpx

log = logging.getLogger("servelm.upstream")


class UpstreamError(Exception):
    """Upstream returned an error or an unexpected response."""


class UpstreamTimeout(Exception):
    """Upstream did not respond in time."""


@dataclass
class StreamChunk:
    delta: str
    usage: Optional[dict[str, Any]] = None


class UpstreamClient:
    def __init__(self, base_url: str, timeout_s: float) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout_s, connect=5.0),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def health(self) -> bool:
        try:
            r = await self._client.get("/health", timeout=3.0)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Non-streaming completion. Returns {"content": str, "usage": dict}."""
        try:
            r = await self._client.post("/v1/chat/completions", json={**payload, "stream": False})
        except httpx.TimeoutException as exc:
            raise UpstreamTimeout(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise UpstreamError(f"transport error: {exc!r}") from exc
        if r.status_code >= 400:
            raise UpstreamError(f"upstream status {r.status_code}")
        try:
            data = r.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise UpstreamError("unexpected upstream response shape") from exc
        return {"content": content or "", "usage": usage}

    async def stream_chat(self, payload: dict[str, Any]) -> AsyncIterator[StreamChunk]:
        """Streaming completion. Yields a StreamChunk per non-empty delta (or usage record)."""
        try:
            async with self._client.stream(
                "POST", "/v1/chat/completions", json={**payload, "stream": True}
            ) as r:
                if r.status_code >= 400:
                    await r.aread()
                    raise UpstreamError(f"upstream status {r.status_code}")
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                        choices = obj.get("choices") or [{}]
                        delta = (choices[0].get("delta") or {}).get("content") or ""
                        usage = obj.get("usage")
                    except (ValueError, AttributeError, IndexError) as exc:
                        raise UpstreamError("unexpected upstream stream chunk") from exc
                    if delta or usage:
                        yield StreamChunk(delta=delta, usage=usage)
        except httpx.TimeoutException as exc:
            raise UpstreamTimeout(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise UpstreamError(f"transport error: {exc!r}") from exc
