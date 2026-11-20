"""Peer sets: default candidates from yfinance Industry/Sector top_companies, user override in DATA_DIR/peers.json.

Each peer is scored with OUR pipeline (EDGAR fundamentals + cached prices) so multiples match the subject's definitions.
"""
import json
import logging
import re
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import yfinance as yf

from app import config
from app.data import prices, service
from app.data.errors import DataError
from app.engine import relative
from app.engine.ri_defaults import ri_base_from_financials
from app.engine.inputs import base_from_fundamentals, ttm_metrics

log = logging.getLogger(__name__)
MAX_PEERS = 8
MIN_MCAP = 2e9  # USD; "large/mid cap". ponytail: single threshold, no US-listing check beyond "has EDGAR 10-K data"
CAND_TTL = timedelta(days=30)
ROW_TTL = 3600
_row_cache: dict[str, tuple[float, dict]] = {}  # ponytail: in-process, single user


def _load(name: str) -> dict:
    p = config.DATA_DIR / name
    return json.loads(p.read_text()) if p.exists() else {}


def _save(name: str, d: dict) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / name).write_text(json.dumps(d, indent=1))


def _top(kind, key) -> list[str]:
    tc = kind(key).top_companies
    return list(tc.index) if tc is not None else []


def candidates(ticker: str) -> list[str]:
    """Same-industry names first, then same-sector names by weight (padding when the industry is tiny, e.g. AAPL's)."""
    c = _load("peer_candidates.json").get(ticker)
    if c and datetime.fromisoformat(c["at"]) > datetime.now(timezone.utc) - CAND_TTL:
        return c["tickers"]
    try:
        i = yf.Ticker(ticker).info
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


def get_override(ticker: str) -> list[str] | None:
    return _load("peers.json").get(ticker.upper())


def set_override(ticker: str, tickers: list[str] | None) -> list[str] | None:
    """None/empty resets to the default set."""
    d = _load("peers.json")
    t = ticker.upper()
    clean = list(dict.fromkeys(s.strip().upper() for s in (tickers or [])))
    for s in clean:
        if not re.fullmatch(r"[A-Z0-9.\-]{1,10}", s):
            raise ValueError(f"bad ticker {s!r}")
    clean = [s for s in clean if s != t][:15]
    if clean:
        d[t] = clean
    else:
        d.pop(t, None)
    _save("peers.json", d)
    return clean or None


def company_row(ticker: str, model: str = "fcff") -> dict:
    """Multiples for one company via our pipeline. Raises DataError/ValueError if unusable; returns a row dict otherwise.
    model "fcff": EV/profit multiples; "residual_income": P/E, P/B, P/TBV. Peers of the other kind are rejected."""
    hit = _row_cache.get(ticker)
    if hit and hit[2] == model and time.time() - hit[0] < ROW_TTL:
        return hit[1]
    f = service.get_fundamentals(ticker)
    if f.sector_model != model:
        raise ValueError("not a financial: not comparable with P/E-P/B-P/TBV multiples" if model == "residual_income"
                         else "financial/REIT: not comparable with FCFF-model multiples")
    px = prices.get_prices(ticker)
    if model == "residual_income":
        if f.financials is None:
            raise ValueError("no financials block")
        b = ri_base_from_financials(f.financials, px.last_price, px.splits, f.shares_outstanding)
        row = {"ticker": ticker, "name": f.name, "price": px.last_price, "market_cap": px.last_price * b.diluted_shares,
               "multiples": relative.fin_multiples(relative.fin_metrics(f.financials, b), px.last_price), "flags": []}
        _row_cache[ticker] = (time.time(), row, model)
        return row
    base = base_from_fundamentals(f, px.last_price, px.splits, px.market_cap)
    row = {"ticker": ticker, "name": f.name, "price": px.last_price, "market_cap": px.last_price * base.diluted_shares,  # $M
           "multiples": relative.current_multiples(ttm_metrics(f), base, px.last_price),
           "flags": [x.code for x in f.quality.flags if x.code == "da_partial" or x.code.startswith("ttm_da")]}  # EV/EBITDA caveats
    _row_cache[ticker] = (time.time(), row, model)
    return row


def _try(ticker: str, min_mcap: float, model: str):
    try:
        row = company_row(ticker, model)
        if row["market_cap"] * 1e6 < min_mcap:
            return None, f"market cap ${row['market_cap'] / 1e3:.1f}B below ${min_mcap / 1e9:.0f}B"
        return row, None
    except (DataError, ValueError) as e:
        return None, getattr(e, "message", None) or getattr(e, "code", None) or str(e)
    except Exception as e:  # one bad peer must never break the page
        return None, f"{type(e).__name__}: {e}"


def resolve(ticker: str, model: str = "fcff") -> dict:
    """-> {source, rows, skipped:[{ticker, reason}]}. Default: first MAX_PEERS usable candidates; custom: all usable (no mcap filter)."""
    ticker = ticker.upper()
    custom = get_override(ticker)
    cands = custom if custom else candidates(ticker)[:MAX_PEERS * 3]
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(lambda s: _try(s, 0 if custom else MIN_MCAP, model), cands))
    usable = [(s, row) for s, (row, _) in zip(cands, res) if row]
    skipped = [{"ticker": s, "reason": why} for s, (row, why) in zip(cands, res) if not row]
    if not custom:  # default: the MAX_PEERS usable candidates closest in size (log market cap) to the target
        try:
            mc = company_row(ticker, model)["market_cap"]
            usable.sort(key=lambda sr: abs(math.log(sr[1]["market_cap"] / mc)))
        except (DataError, ValueError, ZeroDivisionError):
            pass  # no target market cap: keep yfinance's weight order
        skipped += [{"ticker": s, "reason": "beyond peer limit (size-ranked)"} for s, _ in usable[MAX_PEERS:]]
        usable = usable[:MAX_PEERS]
    return {"source": "custom" if custom else "default", "rows": [r for _, r in usable], "skipped": skipped}
