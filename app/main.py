"""Run: .venv/bin/uvicorn app.main:app --reload  ->  http://localhost:8000 (API docs at /docs)"""
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from mcp.server.transport_security import TransportSecuritySettings
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app import config
from app.api import errors
from app.api.baserates import router as baserates_router
from app.api.events import router as events_router
from app.api.export import router as export_router
from app.api.financials import router as financials_router
from app.api.limits import BodySizeLimit
from app.api.models import Health, Readiness
from app.api.observability import RequestContext
from app.api.relative import router as relative_router
from app.api.routes import router
from app.api.scenarios import router as scenarios_router
from app.api.settings import router as settings_router
from app.api.snapshots import router as snapshots_router
from app.api.system import router as system_router
from app.api.valuation_file import router as valuation_file_router
from app.api.watchlist import router as watchlist_router
from app.core import db, readiness
from app.core.observability import configure_logging
from app.core.settings import get_settings
from app.mcp_server.server import build_server, default_tools


# MCP over Streamable HTTP at /mcp (ADR 025): same tools as `python -m app.mcp_server`, same localhost-only policy.
# TrustedHostMiddleware below already rejects foreign Host headers; the SDK's own DNS-rebinding check is set to match.
# The SDK's session manager runs once per instance, so each app startup (lifespan) builds a fresh one.
def _mcp_security() -> TransportSecuritySettings:
    hosts = config.ALLOWED_HOSTS
    return TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                     allowed_hosts=[h for host in hosts for h in (host, f"{host}:*")],
                                     allowed_origins=[o for host in hosts for o in (f"http://{host}", f"http://{host}:*")])


class _McpMount:
    """ASGI hop to the MCP app of the current lifespan; 503 outside one."""
    def __init__(self) -> None:
        self.app: ASGIApp | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.app is None:
            await PlainTextResponse("MCP server not running", status_code=503)(scope, receive, send)
            return
        await self.app(scope, receive, send)


mcp_mount = _McpMount()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not config.sec_user_agent_configured():  # cached data and fixtures still work; live SEC fetches will fail clearly
        logging.getLogger("mosa").warning("SEC_USER_AGENT is not set (or has no email): live SEC data is unavailable. "
                                          "Set it in the environment or .env, e.g. 'Mosa Jane Doe jane@example.com'.")
    db.init()  # create or upgrade DATA_DIR/mosa.db; an edited, already-applied migration stops startup here
    server = build_server(default_tools())
    mcp_mount.app = server.streamable_http_app(streamable_http_path="/", transport_security=_mcp_security())
    try:
        async with server.session_manager.run():
            yield
    finally:
        mcp_mount.app = None


def _operation_id(route: APIRoute) -> str:
    """OpenAPI operationId = the handler name (unique, checked by the client generator): readable generated client names."""
    return route.name


configure_logging(get_settings().log_level, get_settings().log_format)
app = FastAPI(title="Mosa", lifespan=lifespan, generate_unique_id_function=_operation_id)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)
app.add_middleware(BodySizeLimit)  # 413 over 64 kB (#36)
app.add_middleware(RequestContext)  # outermost: X-Request-ID and Server-Timing even on 400/413 from the guards above (#43)
errors.install(app)
app.include_router(router)
app.include_router(relative_router)
app.include_router(snapshots_router)
app.include_router(baserates_router)
app.include_router(scenarios_router)
app.include_router(watchlist_router)
app.include_router(financials_router)
app.include_router(export_router)
app.include_router(valuation_file_router)
app.include_router(system_router)
app.include_router(events_router)
app.include_router(settings_router)
app.mount("/mcp", mcp_mount)


@app.get("/api/health", response_model=Health)
def health():
    """Liveness: the process is up. Use /api/ready to know whether it can serve requests."""
    return {"ok": True}


@app.get("/api/ready", response_model=Readiness, responses={503: {"model": Readiness, "description": "a required check failed"}})
def ready():
    """Readiness: DATA_DIR writable and mosa.db migrated (required); SEC identity (advisory). 503 with reasons if not ready."""
    cs = readiness.checks()
    body = {"ready": readiness.is_ready(cs), "checks": [vars(c) for c in cs]}
    return body if body["ready"] else JSONResponse(Readiness.model_validate(body).model_dump(), status_code=503)


# static file types: a miss on one of these is a real 404 (tickers such as BRK.B contain dots, so "has a dot" is not enough)
_STATIC_EXT = re.compile(r"\.(m?js|css|map|png|jpe?g|gif|svg|ico|webp|avif|woff2?|ttf|otf|json|txt|xml|webmanifest|wasm|html?)$", re.I)


def is_client_route(path: str) -> bool:
    """True for paths the SPA router owns. /api and /assets misses, and missing static files, are not."""
    path = path.lstrip("/")
    if path in ("api", "assets", "mcp") or path.startswith(("api/", "assets/", "mcp/")):
        return False
    return not _STATIC_EXT.search(path)


class SPAFiles(StaticFiles):
    """Client-side routes (/c/AAPL/dcf) have no file on disk: serve index.html so refresh and shared links work.
    Other misses stay 404: after a redeploy, a stale tab's removed lazy chunk must get a 404, not index.html as JS."""
    async def get_response(self, path, scope):
        try:
            r = await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code == 404 and is_client_route(path):
                r = await super().get_response("index.html", scope)
                r.headers["Cache-Control"] = NO_CACHE
                return r
            raise
        r.headers["Cache-Control"] = IMMUTABLE if path.lstrip("/").startswith("assets/") else NO_CACHE
        return r


# Vite puts a content hash in every /assets/ file name, so a name never changes meaning: cache it for a year.
# Everything else (index.html, which points at the current hashes) must be revalidated, or a redeploy goes unseen.
IMMUTABLE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"


# Production: serve the built frontend. In dev, Vite serves it and proxies /api here.
_dist = Path(__file__).resolve().parent.parent / "web" / "dist"
if _dist.is_dir():
    app.mount("/", SPAFiles(directory=_dist, html=True), name="web")
