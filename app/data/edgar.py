"""SEC EDGAR client: ticker->CIK, companyfacts, submissions. Rate limited, cached."""
import json
import threading
import time
from datetime import timedelta

import httpx

from app import config
from app.data import cache
from app.data.errors import EdgarUnavailable, NoFinancials, TickerNotFound
from app.data.overrides import CIK_OVERRIDES

MIN_GAP = 0.12  # seconds between requests => <= ~8 req/s
_lock = threading.Lock()
_last = 0.0


def _get(url: str) -> httpx.Response:
    global _last
    for attempt in range(4):
        with _lock:  # ponytail: global spacing, not a token bucket; fine for one user
            wait = MIN_GAP - (time.monotonic() - _last)
            if wait > 0:
                time.sleep(wait)
            _last = time.monotonic()
        try:
            r = httpx.get(url, headers={"User-Agent": config.sec_user_agent()}, timeout=30, follow_redirects=True)
        except httpx.HTTPError as e:
            if attempt == 3:
                raise EdgarUnavailable(str(e)) from e
        else:
            if r.status_code == 404:
                return r
            if r.status_code not in (403, 429) and r.status_code < 500:
                r.raise_for_status()
                return r
            if attempt == 3:
                raise EdgarUnavailable(f"{url} -> {r.status_code}")
        time.sleep(2 ** attempt)
    raise EdgarUnavailable(url)


def _cached_json(key: str, url: str, ttl: timedelta, refresh: bool):
    """Fetch+cache a JSON doc. On network failure serve stale cache (caller can check cache.age)."""
    if not refresh and cache.is_fresh(key, ttl):
        return json.loads(cache.get_raw(key))
    try:
        r = _get(url)
    except EdgarUnavailable:
        raw = cache.get_raw(key)
        if raw is None:
            raise
        return json.loads(raw)
    if r.status_code == 404:
        raise NoFinancials(f"404 for {url}")
    cache.put_raw(key, r.content)
    return r.json()


def resolve_ticker(ticker: str) -> tuple[int, str]:
    """-> (cik, company name). Applies CIK_OVERRIDES."""
    t = ticker.upper().replace(".", "-")
    data = _cached_json("tickers", "https://www.sec.gov/files/company_tickers.json", timedelta(days=7), False)
    for row in data.values():
        if row["ticker"].upper() == t:
            return CIK_OVERRIDES.get(t, int(row["cik_str"])), row["title"]
    raise TickerNotFound(ticker)


def fetch_companyfacts(cik: int, *, refresh: bool = False, ttl: timedelta = timedelta(hours=24)) -> dict:
    return _cached_json(f"companyfacts:{cik:010d}", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", ttl, refresh)


def fetch_submissions(cik: int) -> dict:
    return _cached_json(f"submissions:{cik:010d}", f"https://data.sec.gov/submissions/CIK{cik:010d}.json", timedelta(days=7), False)


def list_tickers() -> list[dict]:
    """[{ticker, name}] from the cached SEC ticker map (for search)."""
    data = _cached_json("tickers", "https://www.sec.gov/files/company_tickers.json", timedelta(days=7), False)
    return [{"ticker": r["ticker"], "name": r["title"]} for r in data.values()]


def tickers_by_cik() -> dict[int, str]:
    """CIK -> first-listed current ticker (SEC lists the primary class first). Companies no longer listed are absent."""
    data = _cached_json("tickers", "https://www.sec.gov/files/company_tickers.json", timedelta(days=7), False)
    out: dict[int, str] = {}
    for r in data.values():
        out.setdefault(int(r["cik_str"]), r["ticker"])
    for t, cik in CIK_OVERRIDES.items():  # SEC's map can carry a stale CIK (XOM); the override names the filer we actually read
        out[cik] = t
    return out
