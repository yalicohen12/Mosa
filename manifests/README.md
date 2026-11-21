# manifests

Deployment files. Build context is the repo root.

- `Dockerfile` – one image serving the API and the built web app on :8000.
- `Dockerfile.dockerignore` – keeps the build context small and `.env` out of the image (BuildKit reads it next to the Dockerfile).
- `docker-compose.yml` – run it: `docker compose -f manifests/docker-compose.yml up -d --build` (needs `.env` at the repo root).
- `dev.sh` – dev run: API with reload on :8000 plus Vite on :5173 (`manifests/dev.sh`).
- `Tiltfile` – the same under Tilt: `tilt up -f manifests/Tiltfile`.

Tool config (ruff, mypy, pytest) lives in `pyproject.toml`; `uv.lock`, `.python-version` and `.env.example` stay at the root because tools look for them there.
