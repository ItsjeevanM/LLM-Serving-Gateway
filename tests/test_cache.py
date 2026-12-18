from app.cache import ResponseCache


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_put_get():
    c = ResponseCache(max_entries=2, ttl_s=10, clock=FakeClock())
    c.put("a", {"v": 1})
    assert c.get("a") == {"v": 1}
    assert c.get("missing") is None


def test_lru_eviction():
    c = ResponseCache(max_entries=2, ttl_s=10, clock=FakeClock())
    c.put("a", {"v": 1})
    c.put("b", {"v": 2})
    c.get("a")  # a is now most recently used
    c.put("c", {"v": 3})  # evicts b
    assert c.get("b") is None
    assert c.get("a") == {"v": 1}
    assert c.get("c") == {"v": 3}
    assert len(c) == 2


def test_ttl_expiry():
    clock = FakeClock()
    c = ResponseCache(max_entries=2, ttl_s=5, clock=clock)
    c.put("a", {"v": 1})
    clock.t = 4.9
    assert c.get("a") == {"v": 1}
    clock.t = 5.2
    assert c.get("a") is None
    assert len(c) == 0


def test_make_key_is_stable_and_sensitive():
    p1 = {"messages": [{"role": "user", "content": "hi"}], "max_tokens": 8, "temperature": 0.0}
    p2 = {"temperature": 0.0, "max_tokens": 8, "messages": [{"role": "user", "content": "hi"}]}
    p3 = {**p1, "max_tokens": 9}
    assert ResponseCache.make_key(p1) == ResponseCache.make_key(p2)
    assert ResponseCache.make_key(p1) != ResponseCache.make_key(p3)
