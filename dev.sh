#!/usr/bin/env bash
# Dev: API on 0.0.0.0:8000 (reload) + Vite on 0.0.0.0:5173 (proxies /api). Needs SEC_USER_AGENT, e.g.
#   SEC_USER_AGENT="my-valuation-tool you@example.com" ./dev.sh
# Prod: `npm --prefix web run build`, then uvicorn serves web/dist on :8000.
cd "$(dirname "$0")"
: "${SEC_USER_AGENT:?set SEC_USER_AGENT (SEC EDGAR requires an identifying name + email), e.g. SEC_USER_AGENT='my-tool you@example.com' ./dev.sh}"
export SEC_USER_AGENT
.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 &
trap 'kill %1' EXIT
npm --prefix web run dev -- --host 0.0.0.0
