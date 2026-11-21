"""Bounded, single-flight, stale-while-revalidate cache for expensive in-process builds.

Entry age < soft_ttl: served as is. soft_ttl <= age < hard_ttl: served stale while exactly one background reload runs.
age >= hard_ttl or missing: the caller loads it; concurrent callers for the same key wait for that one load (single flight)
and share its result or its exception. Failed loads are not cached. Least-recently-used entries are evicted past maxsize.
"""
from __future__ import annotations

import logging
import threading
import time
import weakref
from collections import OrderedDict
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from typing import Generic, TypeVar

from app.core import observability as obs

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")
log = logging.getLogger(__name__)
_registry: weakref.WeakValueDictionary[str, TTLCache[Hashable, object]] = weakref.WeakValueDictionary()


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, daemon=True, name="cache-reload").start()


@dataclass
class _Entry(Generic[V]):
    value: V
    made: float


@dataclass
class _Flight(Generic[V]):
    done: threading.Event = field(default_factory=threading.Event)
    value: V | None = None
    error: BaseException | None = None
    cancelled: bool = False  # set by invalidate/clear: the result is still returned to waiters but not stored


@dataclass
class CacheStats:
    hits: int = 0
    stale_hits: int = 0
    misses: int = 0
    loads: int = 0
    load_errors: int = 0
    background_reloads: int = 0
    evictions: int = 0


class TTLCache(Generic[K, V]):
    def __init__(self, name: str, *, maxsize: int, soft_ttl: float, hard_ttl: float,
                 clock: Callable[[], float] = time.monotonic, spawn: Callable[[Callable[[], None]], None] = _spawn):
        if not 0 < soft_ttl <= hard_ttl or maxsize < 1:
            raise ValueError("need maxsize >= 1 and 0 < soft_ttl <= hard_ttl")
        self.name, self.maxsize, self.soft_ttl, self.hard_ttl = name, maxsize, soft_ttl, hard_ttl
        self._clock, self._spawn = clock, spawn
        self._data: OrderedDict[K, _Entry[V]] = OrderedDict()
        self._flights: dict[K, _Flight[V]] = {}
        self._lock = threading.Lock()
        self.stats = CacheStats()
        _registry[name] = self  # type: ignore[assignment]

    def get(self, key: K, loader: Callable[[], V]) -> V:
        """Cached value for `key`, loading it with `loader` when missing or expired; timed as the request's `cache` phase."""
        t0 = time.perf_counter()
        value, kind = self._get(key, loader)
        obs.record("cache", (time.perf_counter() - t0) * 1000, f"{self.name} {kind}")
        return value

    def _get(self, key: K, loader: Callable[[], V]) -> tuple[V, str]:
        bg: _Flight[V] | None = None
        with self._lock:
            e = self._data.get(key)
            age = self._clock() - e.made if e else None
            if e is not None and age is not None and age < self.hard_ttl:
                self._data.move_to_end(key)
                if age < self.soft_ttl:
                    self.stats.hits += 1
                    return e.value, "hit"
                self.stats.stale_hits += 1
                if key not in self._flights:  # one background reload per key
                    bg = self._flights[key] = _Flight()
                    self.stats.background_reloads += 1
                stale = e.value
            else:
                stale = None
        if bg is not None:  # scheduled outside the lock: _load takes it again
            flight_bg = bg
            self._spawn(lambda: self._load(key, loader, flight_bg, background=True))
        if e is not None and age is not None and age < self.hard_ttl:
            return stale, "stale"  # type: ignore[return-value]
        with self._lock:
            e2 = self._data.get(key)  # another caller may have finished a load since the first check
            if e2 is not None and self._clock() - e2.made < self.hard_ttl:
                self.stats.hits += 1
                return e2.value, "hit"
            self.stats.misses += 1
            flight = self._flights.get(key)
            owner = flight is None
            if owner:
                flight = self._flights[key] = _Flight()
        if owner:
            self._load(key, loader, flight, background=False)
        else:
            flight.done.wait()
        if flight.error is not None:
            raise flight.error
        return flight.value, "miss"  # type: ignore[return-value]

    def _load(self, key: K, loader: Callable[[], V], flight: _Flight[V], *, background: bool) -> None:
        try:
            value = loader()
        except BaseException as exc:  # noqa: BLE001 - re-raised to waiters; background failures keep the stale entry
            with self._lock:
                self.stats.load_errors += 1
                if self._flights.get(key) is flight:
                    del self._flights[key]
            flight.error = exc
            flight.done.set()
            if background:
                log.warning("cache %s: background reload of %r failed: %s", self.name, key, exc)
            return
        with self._lock:
            self.stats.loads += 1
            if not flight.cancelled:
                self._data[key] = _Entry(value, self._clock())
                self._data.move_to_end(key)
                while len(self._data) > self.maxsize:
                    self._data.popitem(last=False)
                    self.stats.evictions += 1
            if self._flights.get(key) is flight:
                del self._flights[key]
        flight.value = value
        flight.done.set()

    def peek(self, key: K) -> V | None:
        with self._lock:
            e = self._data.get(key)
            return e.value if e else None

    def invalidate(self, key: K) -> None:
        with self._lock:
            self._data.pop(key, None)
            f = self._flights.pop(key, None)
            if f is not None:
                f.cancelled = True

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            for f in self._flights.values():
                f.cancelled = True
            self._flights.clear()

    def __len__(self) -> int:
        return len(self._data)

    def __contains__(self, key: object) -> bool:
        return key in self._data

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {"size": len(self._data), "maxsize": self.maxsize, "soft_ttl_s": self.soft_ttl, "hard_ttl_s": self.hard_ttl,
                    "in_flight": len(self._flights), **vars(self.stats)}


def all_stats() -> dict[str, dict[str, object]]:
    return {name: c.snapshot() for name, c in sorted(_registry.items())}
