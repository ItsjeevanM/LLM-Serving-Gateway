from app.ratelimit import RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_burst_then_block():
    clock = FakeClock()
    rl = RateLimiter(rate=1.0, burst=3, clock=clock)
    assert [rl.check("a") for _ in range(3)] == [0.0, 0.0, 0.0]
    wait = rl.check("a")
    assert wait > 0


def test_refills_over_time():
    clock = FakeClock()
    rl = RateLimiter(rate=2.0, burst=1, clock=clock)
    assert rl.check("a") == 0.0
    assert rl.check("a") > 0
    clock.t += 0.5  # 2 tokens/s * 0.5 s = 1 token
    assert rl.check("a") == 0.0


def test_refill_is_capped_at_burst():
    clock = FakeClock()
    rl = RateLimiter(rate=10.0, burst=2, clock=clock)
    clock.t += 100
    assert rl.check("a") == 0.0
    assert rl.check("a") == 0.0
    assert rl.check("a") > 0


def test_keys_are_independent():
    clock = FakeClock()
    rl = RateLimiter(rate=1.0, burst=1, clock=clock)
    assert rl.check("a") == 0.0
    assert rl.check("a") > 0
    assert rl.check("b") == 0.0


def test_retry_after_is_time_to_next_token():
    clock = FakeClock()
    rl = RateLimiter(rate=4.0, burst=1, clock=clock)
    rl.check("a")
    assert abs(rl.check("a") - 0.25) < 1e-9
