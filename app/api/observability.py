"""HTTP side of observability (#43): X-Request-ID and Server-Timing on every response, one access log line each."""
import logging
import re
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core import observability as obs

log = logging.getLogger("mosa.access")
_SAFE_ID = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")  # a caller's ID is echoed only if it can't inject into headers or logs


class RequestContext:
    """Pure ASGI middleware (no BaseHTTPMiddleware: it would buffer streaming responses such as MCP's)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = next((v.decode("latin-1") for k, v in scope.get("headers", []) if k == b"x-request-id"), "")
        rid = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        timing, token = obs.begin(rid)
        status = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = rid
                headers["Server-Timing"] = timing.header()
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            ms = (time.perf_counter() - timing.start) * 1000
            log.info("%s %s %d %.0f ms", scope.get("method"), scope.get("path"), status, ms,
                     extra={"method": scope.get("method"), "path": scope.get("path"), "status": status, "ms": round(ms, 1)})
            obs.end(token)
