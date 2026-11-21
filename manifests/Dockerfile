# Mosa: one image serving the API and the built web app on :8000 (ADR 012: self-hosted, one user per install).
#   docker compose -f manifests/docker-compose.yml up   (see docker-compose.yml here; needs SEC_USER_AGENT in .env)

# --- web build ---------------------------------------------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# --- runtime -----------------------------------------------------------------------------------------------
FROM python:3.14-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    DATA_DIR=/data
WORKDIR /app

# runtime dependencies only, exactly as pinned in uv.lock (no test or lint tools in the image)
COPY --from=ghcr.io/astral-sh/uv:0.8.15 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache

COPY app/ app/
COPY scripts/ scripts/
COPY --from=web /src/web/dist web/dist

# unprivileged user; DATA_DIR is the only writable path (SQLite cache, mosa.db, Damodaran CSVs)
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin mosa \
    && mkdir -p /data && chown mosa:mosa /data
USER mosa
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/ready', timeout=4).status == 200 else 1)"

# one worker: caches, rate limiters and the MCP session manager live in-process (ADR 021)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
