"""Bounded admission queue: at most `max_inflight` running, at most `max_queue` waiting."""

from __future__ import annotations

import asyncio
from typing import Callable, Optional


class QueueFull(Exception):
    """Raised when the waiting line is already at capacity."""


class Slot:
    """A held in-flight slot. `release()` is idempotent so it is safe to call from several places."""

    def __init__(self, queue: "AdmissionQueue") -> None:
        self._queue = queue
        self._released = False

    def release(self) -> None:
        if not self._released:
            self._released = True
            self._queue._release()


class AdmissionQueue:
    def __init__(
        self,
        max_inflight: int,
        max_queue: int,
        on_change: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        self.max_inflight = max_inflight
        self.max_queue = max_queue
        self._sem = asyncio.Semaphore(max_inflight)
        self._waiting = 0
        self._inflight = 0
        self._on_change = on_change

    @property
    def waiting(self) -> int:
        return self._waiting

    @property
    def inflight(self) -> int:
        return self._inflight

    def _notify(self) -> None:
        if self._on_change is not None:
            self._on_change(self._waiting, self._inflight)

    async def acquire(self) -> Slot:
        """Wait for a slot. Raises QueueFull immediately if no slot is free and the line is full."""
        if self._sem.locked() and self._waiting >= self.max_queue:
            raise QueueFull()
        self._waiting += 1
        self._notify()
        try:
            await self._sem.acquire()
        except BaseException:
            self._waiting -= 1
            self._notify()
            raise
        self._waiting -= 1
        self._inflight += 1
        self._notify()
        return Slot(self)

    def _release(self) -> None:
        self._inflight -= 1
        self._sem.release()
        self._notify()
