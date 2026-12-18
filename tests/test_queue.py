import asyncio

import pytest

from app.queue import AdmissionQueue, QueueFull


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def test_acquire_up_to_max_inflight():
    q = AdmissionQueue(max_inflight=2, max_queue=1)
    s1 = await q.acquire()
    s2 = await q.acquire()
    assert q.inflight == 2 and q.waiting == 0
    s1.release()
    s2.release()
    assert q.inflight == 0


async def test_waiter_runs_after_release():
    q = AdmissionQueue(max_inflight=1, max_queue=1)
    s1 = await q.acquire()
    waiter = asyncio.create_task(q.acquire())
    await settle()
    assert q.waiting == 1 and not waiter.done()
    s1.release()
    s2 = await waiter
    assert q.waiting == 0 and q.inflight == 1
    s2.release()
    assert q.inflight == 0


async def test_queue_full_raises():
    q = AdmissionQueue(max_inflight=1, max_queue=1)
    s1 = await q.acquire()
    waiter = asyncio.create_task(q.acquire())
    await settle()
    with pytest.raises(QueueFull):
        await q.acquire()
    s1.release()
    (await waiter).release()


async def test_zero_queue_rejects_when_busy():
    q = AdmissionQueue(max_inflight=1, max_queue=0)
    s1 = await q.acquire()
    with pytest.raises(QueueFull):
        await q.acquire()
    s1.release()


async def test_release_is_idempotent():
    q = AdmissionQueue(max_inflight=1, max_queue=0)
    s1 = await q.acquire()
    s1.release()
    s1.release()
    assert q.inflight == 0
    # A second release must not have freed a phantom slot.
    a = await q.acquire()
    with pytest.raises(QueueFull):
        await q.acquire()
    a.release()


async def test_cancelled_waiter_does_not_leak():
    q = AdmissionQueue(max_inflight=1, max_queue=2)
    s1 = await q.acquire()
    waiter = asyncio.create_task(q.acquire())
    await settle()
    assert q.waiting == 1
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter
    assert q.waiting == 0
    s1.release()
    assert q.inflight == 0


async def test_on_change_reports_depth():
    seen: list[tuple[int, int]] = []
    q = AdmissionQueue(max_inflight=1, max_queue=1, on_change=lambda w, i: seen.append((w, i)))
    s = await q.acquire()
    s.release()
    assert seen[-1] == (0, 0)
    assert (0, 1) in seen
