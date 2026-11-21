"""Default peer candidates: Yahoo's same-industry, then same-sector top companies, cached in DATA_DIR/peer_candidates.json.

Scoring the candidates and user overrides live in app/services/peers.py and app/repositories/peers.py (ADR 019)."""
import json
import logging
from datetime import datetime, timedelta, timezone

import yfinance as yf

from app import config
from app.data import yahoo

log = logging.getLogger(__name__)
CAND_TTL = timedelta(days=30)


def _load(name: str) -> dict:
    p = config.DATA_DIR / name
    return json.loads(p.read_text()) if p.exists() else {}


def _save(name: str, d: dict) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / name).write_text(json.dumps(d, indent=1))


def _top(kind, key) -> list[str]:
    tc = yahoo.call(lambda: kind(key).top_companies)
    return list(tc.index) if tc is not None else []


def candidates(ticker: str) -> list[str]:
    """Same-industry names first, then same-sector names by weight (padding when the industry is tiny, e.g. AAPL's)."""
    c = _load("peer_candidates.json").get(ticker)
    if c and datetime.fromisoformat(c["at"]) > datetime.now(timezone.utc) - CAND_TTL:
        return c["tickers"]
    try:
        i = yahoo.call(lambda: yf.Ticker(ticker).info)
        out = []
        for kind, key in ((yf.Industry, i.get("industryKey")), (yf.Sector, i.get("sectorKey"))):
            if key:
                out += [s for s in _top(kind, key) if s not in out and s != ticker]
    except Exception as e:  # yfinance is unofficial; fall back to stale list or nothing
        log.warning("peer candidates failed for %s: %s", ticker, e)
        return c["tickers"] if c else []
    d = _load("peer_candidates.json")
    d[ticker] = {"at": datetime.now(timezone.utc).isoformat(), "tickers": out}
    _save("peer_candidates.json", d)
    return out
