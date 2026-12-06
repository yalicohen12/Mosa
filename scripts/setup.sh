#!/usr/bin/env bash
# One-time setup after `git clone`; safe to re-run. Then: tilt up -f manifests/Tiltfile
#   scripts/setup.sh                                  # asks for your SEC name + email if .env has none
#   SEC_USER_AGENT="Your Name you@example.com" scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."  # repo root

need() { command -v "$1" >/dev/null || { echo "Missing $1: $2" >&2; exit 1; }; }
need uv "install from https://docs.astral.sh/uv/"
need node "install Node.js 20+"
need npm "install Node.js 20+"
command -v tilt >/dev/null || echo "Note: tilt is not installed (https://tilt.dev). You can run manifests/dev.sh instead." >&2

[ -f .env ] || cp .env.example .env
ua="${SEC_USER_AGENT:-$(sed -n 's/^SEC_USER_AGENT=//p' .env | tr -d '"'"'" | head -1)}"
if [[ "$ua" != *@*.* || "$ua" == *you@example.com* ]]; then  # the .env.example placeholder does not count
  read -r -p "SEC EDGAR needs a name and an email (e.g. Jane Doe jane@mail.com): " ua
  [[ "$ua" == *@*.* ]] || { echo "That needs an email address." >&2; exit 1; }
fi
grep -q '^SEC_USER_AGENT=' .env && sed -i.bak "s|^SEC_USER_AGENT=.*|SEC_USER_AGENT=\"$ua\"|" .env && rm -f .env.bak \
  || echo "SEC_USER_AGENT=\"$ua\"" >> .env

uv sync
npm --prefix web ci

# Market data the valuations use (Damodaran ERP, industry betas); without it ERP falls back to 4.5%. Not fatal if the site is down.
uv run --with xlrd --with openpyxl python scripts/fetch_damodaran.py --history \
  || echo "Warning: could not fetch Damodaran tables; re-run scripts/setup.sh later (ERP defaults to 4.5% until then)." >&2

echo "Done. Start Mosa with: tilt up -f manifests/Tiltfile   (UI http://localhost:5173, API :8000)"
