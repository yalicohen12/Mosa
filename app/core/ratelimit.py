"""Process-wide rate limiting and retry with backoff for upstream data sources (ADR 022).

TokenBucket: `rate` tokens per second, at most `burst` stored. Any 1-second window then admits at most burst + rate
requests, so EDGAR (SEC fair-access limit 10 req/s) uses rate 8, burst 2. One bucket per upstream, shared by every caller
in the process (request handlers, background reloads, jobs); single worker per ADR 021, so process-wide is global.
"""
from __future__ import annotations

import logging
import random
import threading
import time
import weakref
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from app.core import observability as obs

T = TypeVar("T")
log = logging.getLogger("app.upstream")
_buckets: weakref.WeakValueDictionary[str, TokenBucket] = weakref.WeakValueDictionary()


@dataclass
class BucketStats:
    requests: int = 0
    waited_s: float = 0.0
    max_wait_s: float = 0.0
    retries: int = 0
    failures: int = 0


class TokenBucket:
    def __init__(self, name: str, *, rate: float, burst: float, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        if rate <= 0 or burst < 1:
            raise ValueError("need rate > 0 and burst >= 1")
        self.name, self.rate, self.burst = name, rate, burst
        self._clock, self._sleep = clock, sleep
        self._tokens = burst
        self._last = clock()
        self._lock = threading.Lock()
        self.stats = BucketStats()
        _buckets[name] = self

    def _reserve(self) -> float:
        """Take one token now (possibly going negative) and return how long the caller must wait for it."""
        with self._lock:
            now = self._clock()
            self._tokens = min(self.burst, self._tokens + (now - self._last) * self.rate)
            self._last = now
            self._tokens -= 1
            wait = 0.0 if self._tokens >= 0 else -self._tokens / self.rate
            self.stats.requests += 1
            self.stats.waited_s += wait
            self.stats.max_wait_s = max(self.stats.max_wait_s, wait)
            return wait

    def try_acquire(self) -> float:
        """Non-blocking: take a token and return 0, or take nothing and return seconds until one is available."""
        with self._lock:
            now = self._clock()
            self._tokens = min(self.burst, self._tokens + (now - self._last) * self.rate)
            self._last = now
            if self._tokens >= 1:
                self._tokens -= 1
                self.stats.requests += 1
                return 0.0
            self.stats.failures += 1  # counted as a rejection
            return (1 - self._tokens) / self.rate

    def acquire(self) -> float:
        wait = self._reserve()  # reserved under the lock, slept outside it: waiters queue in order without blocking each other
        if wait > 0:
            self._sleep(wait)
        return wait

    def snapshot(self) -> dict[str, object]:
        return {"rate_per_s": self.rate, "burst": self.burst, **vars(self.stats)}


class Retryable(Exception):
    """Raised by an upstream call that may succeed later (429, 5xx, timeout). `retry_after` in seconds if the server said."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


def call_with_backoff(bucket: TokenBucket, fn: Callable[[], T], *, tries: int = 4, base: float = 1.0, cap: float = 30.0,
                      sleep: Callable[[float], None] | None = None, rng: Callable[[], float] = random.random) -> T:
    """Run `fn` under `bucket`; on Retryable wait (full-jitter exponential, or Retry-After) and try again, up to `tries` times.
    The last Retryable is re-raised for the caller to map onto its typed error."""
    for attempt in range(tries):
        bucket.acquire()
        t0 = time.monotonic()
        try:
            out = fn()
        except Retryable as e:
            obs.log_upstream(bucket.name, (time.monotonic() - t0) * 1000, error=str(e)[:200])
            if attempt == tries - 1:
                bucket.stats.failures += 1
                log.warning("%s: giving up after %d tries: %s", bucket.name, tries, e)
                raise
            delay = e.retry_after if e.retry_after is not None else rng() * min(cap, base * 2 ** attempt)
            bucket.stats.retries += 1
            log.info("%s: retry %d in %.1fs: %s", bucket.name, attempt + 1, delay, e)
            (sleep or time.sleep)(min(cap, delay))
            continue
        status = getattr(out, "status_code", None)  # httpx responses; yfinance results have none
        body = getattr(out, "content", None)
        obs.log_upstream(bucket.name, (time.monotonic() - t0) * 1000, status=status if isinstance(status, int) else None,
                         size=len(body) if isinstance(body, bytes) else None)
        return out
    raise RuntimeError("unreachable")


class KeyedLimiter:
    """One non-blocking bucket per key (client address), LRU-bounded so unique keys can't grow memory without limit."""

    def __init__(self, name: str, *, rate: float, burst: float, max_keys: int = 1024, clock: Callable[[], float] = time.monotonic):
        self.name, self.rate, self.burst, self.max_keys, self._clock = name, rate, burst, max_keys, clock
        self._buckets: OrderedDict[str, TokenBucket] = OrderedDict()
        self._lock = threading.Lock()
        self.rejected = 0

    def check(self, key: str) -> float:
        """0 if allowed, else seconds the caller should wait."""
        with self._lock:
            b = self._buckets.get(key)
            if b is None:
                b = self._buckets[key] = TokenBucket(f"{self.name}:{key}", rate=self.rate, burst=self.burst, clock=self._clock)
                _buckets.pop(b.name, None)  # per-client buckets are not listed individually
                while len(self._buckets) > self.max_keys:
                    self._buckets.popitem(last=False)
            self._buckets.move_to_end(key)
        wait = b.try_acquire()
        if wait:
            self.rejected += 1
        return wait


EDGAR = TokenBucket("edgar", rate=8, burst=2)
YAHOO = TokenBucket("yahoo", rate=2, burst=2)


def all_stats() -> dict[str, dict[str, object]]:
    return {n: b.snapshot() for n, b in sorted(_buckets.items())}
