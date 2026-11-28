#!/usr/bin/env bash
# Dev: API on 127.0.0.1:8000 (reload) + Vite on 127.0.0.1:5173 (proxies /api). Needs SEC_USER_AGENT, e.g.
#   SEC_USER_AGENT="my-valuation-tool you@example.com" manifests/dev.sh
# LAN access (no authentication!): HOST=0.0.0.0 manifests/dev.sh
# Prod: `npm --prefix web run build`, then uvicorn serves web/dist on :8000.
cd "$(dirname "$0")/.."  # repo root
: "${SEC_USER_AGENT:?set SEC_USER_AGENT (SEC EDGAR requires an identifying name + email), e.g. SEC_USER_AGENT='my-tool you@example.com' manifests/dev.sh}"
export SEC_USER_AGENT
HOST="${HOST:-127.0.0.1}"
case "$HOST" in
  127.0.0.1|localhost|::1) ;;
  *) echo "WARNING: binding to $HOST: Mosa has no authentication, so anyone on your network can use it (including data fetches and Monte Carlo)." >&2
     export MOSA_ALLOWED_HOSTS="${MOSA_ALLOWED_HOSTS:-*}" ;;  # LAN clients use the machine's IP or name as Host
esac
.venv/bin/uvicorn app.main:app --reload --host "$HOST" &
trap 'kill %1' EXIT
npm --prefix web run dev -- --host "$HOST"
