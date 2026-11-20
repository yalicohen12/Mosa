"""Run: .venv/bin/uvicorn app.main:app --reload  ->  http://localhost:8000 (API docs at /docs)"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.relative import router as relative_router
from app.api.routes import router

app = FastAPI(title="Mosa")
app.include_router(router)
app.include_router(relative_router)


@app.get("/api/health")
def health():
    return {"ok": True}


# Production: serve the built frontend. In dev, Vite serves it and proxies /api here.
_dist = Path(__file__).resolve().parent.parent / "web" / "dist"
if _dist.is_dir():
    class SPAFiles(StaticFiles):
        """Client-side routes (/c/AAPL/dcf) have no file on disk: serve index.html so refresh and shared links work. /api misses stay 404."""
        async def get_response(self, path, scope):
            try:
                return await super().get_response(path, scope)
            except StarletteHTTPException as e:
                if e.status_code == 404 and not path.startswith("api/"):
                    return await super().get_response("index.html", scope)
                raise

    app.mount("/", SPAFiles(directory=_dist, html=True), name="web")
