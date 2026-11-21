# manifests

Deployment files. Build context is the repo root.

- `Dockerfile` – one image serving the API and the built web app on :8000.
- `Dockerfile.dockerignore` – keeps the build context small and `.env` out of the image (BuildKit reads it next to the Dockerfile).
- `docker-compose.yml` – run it: `docker compose -f manifests/docker-compose.yml up -d --build` (needs `.env` at the repo root).
