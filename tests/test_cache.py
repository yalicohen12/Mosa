import threading
import time

import pytest

from app.core.cache import TTLCache, all_stats


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def sync(fn):  # run background reloads inline so tests are deterministic
    fn()


def make(maxsize=4, clock=None, spawn=sync, name="t"):
    return TTLCache(name, maxsize=maxsize, soft_ttl=10, hard_ttl=100, clock=clock or Clock(), spawn=spawn)


def test_cold_key_concurrent_requests_build_once():
    c = TTLCache("cold", maxsize=4, soft_ttl=10, hard_ttl=100)
    calls, gate = [], threading.Event()

    def loader():
        calls.append(1)
        gate.wait(2)
        return "v"

    out: list[str] = []
    ts = [threading.Thread(target=lambda: out.append(c.get("AAPL", loader))) for _ in range(8)]
    for t in ts:
        t.start()
    time.sleep(0.1)
    gate.set()
    for t in ts:
        t.join(2)
    assert calls == [1] and out == ["v"] * 8


def test_soft_expired_served_stale_while_one_reload_runs():
    clk, pending = Clock(), []
    c = make(clock=clk, spawn=pending.append)  # capture the background job instead of running it
    assert c.get("k", lambda: 1) == 1
    clk.t = 50  # soft-expired, not hard
    assert c.get("k", lambda: 2) == 1 and c.get("k", lambda: 3) == 1
    assert len(pending) == 1  # only one reload scheduled
    pending[0]()
    assert c.get("k", lambda: 4) == 2 and c.stats.stale_hits == 2


def test_hard_expired_blocks_and_reloads():
    clk = Clock()
    c = make(clock=clk)
    c.get("k", lambda: 1)
    clk.t = 200
    assert c.get("k", lambda: 2) == 2


def test_bound_and_lru_eviction():
    c = make(maxsize=3)
    for k in "abc":
        c.get(k, lambda k=k: k)
    c.get("a", lambda: "x")  # touch a -> b is least recently used
    c.get("d", lambda: "d")
    assert len(c) == 3 and "b" not in c and "a" in c and c.stats.evictions == 1


def test_errors_propagate_and_are_not_cached():
    c = make()
    with pytest.raises(ValueError):
        c.get("k", lambda: (_ for _ in ()).throw(ValueError("boom")))
    assert c.get("k", lambda: 5) == 5 and c.stats.load_errors == 1


def test_background_failure_keeps_stale_value():
    clk = Clock()
    c = make(clock=clk)
    c.get("k", lambda: 1)
    clk.t = 50

    def bad():
        raise RuntimeError("upstream down")

    assert c.get("k", bad) == 1
    assert c.peek("k") == 1 and c.stats.load_errors == 1


def test_invalidate_drops_entry_and_inflight_result():
    c = make(spawn=lambda fn: None)
    c.get("k", lambda: 1)
    c.invalidate("k")
    assert "k" not in c and c.get("k", lambda: 2) == 2


def test_stats_registry():
    c = make(name="registry-check")  # the registry holds weak references: keep it alive
    c.get("k", lambda: 1)
    s = all_stats()["registry-check"]
    assert s["size"] == 1 and s["misses"] == 1 and s["maxsize"] == 4


def test_system_status_endpoint():
    from fastapi.testclient import TestClient

    from app.main import app
    r = TestClient(app).get("/api/system/status")
    assert r.status_code == 200
    assert {"company_context", "relative_context"} <= set(r.json()["caches"])
