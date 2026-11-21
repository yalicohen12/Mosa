import threading

import httpx
import pytest

from app.core import ratelimit
from app.core.ratelimit import Retryable, TokenBucket, call_with_backoff


class FakeTime:
    """Clock + sleep pair: sleeping advances the clock, so waits are exact and instant."""

    def __init__(self) -> None:
        self.t = 0.0
        self.lock = threading.Lock()

    def clock(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        with self.lock:
            self.t += s


def test_bucket_never_exceeds_burst_plus_rate_in_any_second():
    ft = FakeTime()
    b = TokenBucket("t-edgar", rate=8, burst=2, clock=ft.clock, sleep=ft.sleep)
    stamps = []
    for _ in range(100):
        b.acquire()
        stamps.append(ft.t)
    for i, s in enumerate(stamps):
        assert sum(1 for x in stamps[i:] if x < s + 1.0) <= 10  # SEC fair-access limit
    assert stamps[-1] == pytest.approx((100 - 2) / 8)  # sustained 8/s after the burst


def test_concurrent_acquire_is_serialised_in_real_time():
    b = TokenBucket("t-real", rate=200, burst=1)
    n, ts = 40, []
    lock = threading.Lock()

    def worker():
        b.acquire()
        import time
        with lock:
            ts.append(time.monotonic())

    threads = [threading.Thread(target=worker) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert len(ts) == n and max(ts) - min(ts) >= (n - 1) / 200 * 0.8


def test_backoff_retries_then_raises_and_honours_retry_after():
    ft = FakeTime()
    b = TokenBucket("t-retry", rate=100, burst=5, clock=ft.clock, sleep=ft.sleep)
    calls, sleeps = [], []

    def flaky():
        calls.append(1)
        raise Retryable("429", retry_after=3 if len(calls) == 1 else None)

    with pytest.raises(Retryable):
        call_with_backoff(b, flaky, tries=3, base=1, sleep=sleeps.append, rng=lambda: 1.0)
    assert len(calls) == 3 and sleeps == [3, 2]  # Retry-After first, then full-jitter cap base*2**1
    assert b.stats.retries == 2 and b.stats.failures == 1


def test_backoff_succeeds_after_transient_error():
    b = TokenBucket("t-ok", rate=100, burst=5)
    state = {"n": 0}

    def once():
        state["n"] += 1
        if state["n"] < 2:
            raise Retryable("503")
        return "ok"

    assert call_with_backoff(b, once, sleep=lambda s: None) == "ok"


def test_edgar_get_retries_429_and_maps_to_typed_error(monkeypatch):
    from app.data import edgar
    from app.data.errors import EdgarUnavailable
    codes = iter([429, 200])
    monkeypatch.setattr(ratelimit.time, "sleep", lambda s: None)
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(next(codes), request=httpx.Request("GET", "https://x")))
    assert edgar._get("https://x").status_code == 200
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(503, request=httpx.Request("GET", "https://x")))
    with pytest.raises(EdgarUnavailable):
        edgar._get("https://x")


def test_yahoo_rate_limit_is_retried_then_typed(monkeypatch):
    from yfinance.exceptions import YFRateLimitError

    from app.data import yahoo
    from app.data.errors import PriceUnavailable
    monkeypatch.setattr(ratelimit.time, "sleep", lambda s: None)
    n = {"c": 0}

    def limited():
        n["c"] += 1
        raise YFRateLimitError()

    with pytest.raises(PriceUnavailable):
        yahoo.call(limited, tries=3)
    assert n["c"] == 3


def test_latest_financial_accession_skips_non_financial_forms(monkeypatch):
    from app.data import edgar
    doc = {"filings": {"recent": {"form": ["4", "8-K", "10-Q", "10-K"], "accessionNumber": ["a4", "a8", "aq", "ak"]}}}
    monkeypatch.setattr(edgar, "_get", lambda url: httpx.Response(200, json=doc, request=httpx.Request("GET", url)))
    assert edgar.latest_financial_accession(320193) == "aq"
