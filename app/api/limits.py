"""Request limits (#36): body size and per-client compute rate. In-process, no extra infrastructure (single worker, ADR 021).

Limits are set so normal use never hits them: one slider drag sends at most one valuation + one sensitivity request in
flight at a time (the web client coalesces), i.e. a few requests per second, against a budget of 20/s with a burst of 40.
"""
import json

from fastapi import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import RateLimited
from app.core.ratelimit import KeyedLimiter

MAX_BODY_BYTES = 64 * 1024  # largest real body (MC config + RI assumptions + growth path) is a few kB
COMPUTE = KeyedLimiter("compute", rate=20, burst=40)


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def compute_limit(request: Request) -> None:
    """Dependency for CPU-heavy endpoints (valuation, sensitivity, Monte Carlo, relative, rerun)."""
    wait = COMPUTE.check(client_key(request))
    if wait:
        raise RateLimited("too many valuation requests; slow down", wait)


class BodySizeLimit:
    """Reject request bodies over `max_bytes` with 413, by Content-Length up front or by counting a streamed body."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        length = dict(scope.get("headers") or []).get(b"content-length")
        if length is not None and length.isdigit() and int(length) > self.max_bytes:
            await self._reject(send)
            return
        seen = 0

        async def counted() -> Message:
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > self.max_bytes:
                    raise _TooLarge
            return msg

        try:
            await self.app(scope, counted, send)
        except _TooLarge:
            await self._reject(send)

    async def _reject(self, send: Send) -> None:
        body = json.dumps({"detail": "request body too large", "code": "payload_too_large",
                           "message": f"request body over {self.max_bytes // 1024} kB", "retryable": False}).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


class _TooLarge(Exception):
    pass
