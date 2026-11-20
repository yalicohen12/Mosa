"""Run: .venv/bin/uvicorn app.main:app --reload  ->  http://localhost:8000 (API docs at /docs)"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.relative import router as relative_router
from app.api.routes import router

app = FastAPI(title="Valuations")
app.include_router(router)
app.include_router(relative_router)


@app.get("/api/health")
def health():
    return {"ok": True}


# Production: serve the built frontend. In dev, Vite serves it and proxies /api here.
_dist = Path(__file__).resolve().parent.parent / "web" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="web")
