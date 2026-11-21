"""Run: .venv/bin/uvicorn app.main:app --reload  ->  http://localhost:8000 (API docs at /docs)"""
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import config
from app.api import errors
from app.api.limits import BodySizeLimit
from app.api.models import Health
from app.api.relative import router as relative_router
from app.api.routes import router
from app.api.baserates import router as baserates_router
from app.api.financials import router as financials_router
from app.api.valuation_file import router as valuation_file_router
from app.api.scenarios import router as scenarios_router
from app.api.watchlist import router as watchlist_router
from app.api.snapshots import router as snapshots_router
from app.api.system import router as system_router
from app.core import db


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    db.init()  # create or upgrade DATA_DIR/mosa.db; an edited, already-applied migration stops startup here
    yield


def _operation_id(route: APIRoute) -> str:
    """OpenAPI operationId = the handler name (unique, checked by the client generator): readable generated client names."""
    return route.name


app = FastAPI(title="Mosa", lifespan=lifespan, generate_unique_id_function=_operation_id)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)
app.add_middleware(BodySizeLimit)  # 413 over 64 kB (#36)
errors.install(app)
app.include_router(router)
app.include_router(relative_router)
app.include_router(snapshots_router)
app.include_router(baserates_router)
app.include_router(scenarios_router)
app.include_router(watchlist_router)
app.include_router(financials_router)
app.include_router(valuation_file_router)
app.include_router(system_router)


@app.get("/api/health", response_model=Health)
def health():
    return {"ok": True}


# static file types: a miss on one of these is a real 404 (tickers such as BRK.B contain dots, so "has a dot" is not enough)
_STATIC_EXT = re.compile(r"\.(m?js|css|map|png|jpe?g|gif|svg|ico|webp|avif|woff2?|ttf|otf|json|txt|xml|webmanifest|wasm|html?)$", re.I)


def is_client_route(path: str) -> bool:
    """True for paths the SPA router owns. /api and /assets misses, and missing static files, are not."""
    path = path.lstrip("/")
    if path in ("api", "assets") or path.startswith(("api/", "assets/")):
        return False
    return not _STATIC_EXT.search(path)


class SPAFiles(StaticFiles):
    """Client-side routes (/c/AAPL/dcf) have no file on disk: serve index.html so refresh and shared links work.
    Other misses stay 404: after a redeploy, a stale tab's removed lazy chunk must get a 404, not index.html as JS."""
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code == 404 and is_client_route(path):
                return await super().get_response("index.html", scope)
            raise


# Production: serve the built frontend. In dev, Vite serves it and proxies /api here.
_dist = Path(__file__).resolve().parent.parent / "web" / "dist"
if _dist.is_dir():
    app.mount("/", SPAFiles(directory=_dist, html=True), name="web")
