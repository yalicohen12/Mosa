"""Per-request timing phases (Server-Timing), structured logs and log redaction (#43); the HTTP middleware that
attaches request IDs and the headers is app/api/observability.py.

- Every HTTP response carries `X-Request-ID` (the caller's, if it is a safe token, else a new one) and `Server-Timing`
  with `app` (total) plus the phases recorded while handling it: `cache` (company-data cache, desc hit/miss),
  `data` (upstream SEC/Yahoo/FRED calls, desc = count) and `engine` (valuation math).
- One access log line per request; one log line per upstream call (source, status, ms, bytes).
- Log records are redacted: anything that looks like an email address is masked, so the SEC identity never reaches logs.

Phases live in a ContextVar holding a mutable object, so time recorded in FastAPI's worker threads (which copy the
context) lands on the request that started it. Work outside a request (jobs, background reloads) records nothing.
"""
from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol, TypeVar


class _Response(Protocol):
    @property
    def status_code(self) -> int: ...
    @property
    def content(self) -> bytes: ...


_HasStatus = TypeVar("_HasStatus", bound=_Response)

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


@dataclass
class Phase:
    ms: float = 0.0
    count: int = 0
    desc: str = ""


class _Upstream:
    """Handle for `timed_upstream`: `done(response)` records its status and size."""

    def __init__(self) -> None:
        self.status: int | None = None
        self.size: int | None = None

    def done(self, response: _HasStatus) -> _HasStatus:
        self.status = response.status_code
        self.size = len(response.content)
        return response


@dataclass
class RequestTiming:
    request_id: str
    start: float = field(default_factory=time.perf_counter)
    phases: dict[str, Phase] = field(default_factory=dict)

    def add(self, name: str, ms: float, desc: str | None = None) -> None:
        p = self.phases.setdefault(name, Phase())
        p.ms += ms
        p.count += 1
        if desc:
            p.desc = desc if not p.desc or p.desc == desc else "mixed"

    def header(self) -> str:
        total = (time.perf_counter() - self.start) * 1000
        parts = [f"app;dur={total:.1f}"]
        for name, p in self.phases.items():
            desc = p.desc or (f"{p.count} calls" if p.count > 1 else "")
            parts.append(f'{name};dur={p.ms:.1f}' + (f';desc="{desc}"' if desc else ""))
        return ", ".join(parts)


_current: ContextVar[RequestTiming | None] = ContextVar("mosa_request", default=None)


def begin(request_id: str) -> tuple[RequestTiming, Token[RequestTiming | None]]:
    """Start timing a request; returns (timing, token) for `end`."""
    t = RequestTiming(request_id)
    return t, _current.set(t)


def end(token: Token[RequestTiming | None]) -> None:
    _current.reset(token)


def current_request_id() -> str | None:
    t = _current.get()
    return t.request_id if t else None


def record(phase: str, ms: float, desc: str | None = None) -> None:
    """Add `ms` to a phase of the current request; a no-op outside a request."""
    t = _current.get()
    if t is not None:
        t.add(phase, ms, desc)


@contextmanager
def timed(phase: str, desc: str | None = None) -> Iterator[None]:
    t0 = time.perf_counter()
    try:
        yield
    finally:
        record(phase, (time.perf_counter() - t0) * 1000, desc)


@contextmanager
def timed_upstream(source: str) -> Iterator[_Upstream]:
    """For upstream calls that don't go through a rate-limited bucket (FRED, Treasury): one log line, `data` phase."""
    up = _Upstream()
    t0 = time.perf_counter()
    try:
        yield up
    except Exception as e:
        log_upstream(source, (time.perf_counter() - t0) * 1000, status=up.status, error=type(e).__name__)
        raise
    log_upstream(source, (time.perf_counter() - t0) * 1000, status=up.status, size=up.size)


def log_upstream(source: str, ms: float, status: int | None = None, size: int | None = None, error: str | None = None) -> None:
    """One line per upstream call, also counted in the request's `data` phase."""
    record("data", ms)
    logging.getLogger("mosa.upstream").info(
        "upstream %s %s in %.0f ms", source, status if status is not None else (error or "ok"), ms,
        extra={"source": source, "status": status, "ms": round(ms, 1), "bytes": size, "error": error})


# ---- logging setup

_STD = set(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime", "taskName"}


def redact(text: str) -> str:
    return _EMAIL.sub("[email]", text)


class _Redact(logging.Filter):
    """Mask email addresses in the rendered message and in extra string fields (the SEC identity contains one)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        for k, v in vars(record).items():
            if k not in _STD and isinstance(v, str):
                setattr(record, k, redact(v))
        record.request_id = current_request_id() or "-"
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname, "logger": record.name, "msg": record.getMessage(),
        }
        out.update({k: v for k, v in vars(record).items() if k not in _STD and v is not None})
        if record.exc_info:
            out["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(out, default=str)


def configure_logging(level: str = "INFO", fmt: str = "text") -> None:
    """Root handler for the app's loggers; uvicorn's own access log is redundant with ours and is silenced."""
    handler = logging.StreamHandler()
    handler.addFilter(_Redact())
    handler.setFormatter(JsonFormatter() if fmt == "json" else
                         logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"))
    root = logging.getLogger()
    for h in list(root.handlers):
        if getattr(h, "_mosa", False):
            root.removeHandler(h)
    handler._mosa = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(level)
    for noisy in ("httpx", "httpcore", "urllib3", "yfinance", "peewee"):
        logging.getLogger(noisy).setLevel(max(logging.WARNING, logging.getLevelName(level)))
    logging.getLogger("uvicorn.access").disabled = True
