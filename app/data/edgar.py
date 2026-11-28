"""SEC EDGAR client: ticker->CIK, companyfacts, submissions. Rate limited, cached."""
import json
from datetime import timedelta

import httpx

from app import config
from app.core import ratelimit
from app.data import cache
from app.data.errors import EdgarUnavailable, NoFinancials, TickerNotFound
from app.data.overrides import CIK_OVERRIDES

FINANCIAL_FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "20-F", "20-F/A", "40-F", "40-F/A"}


def _retry_after(r: httpx.Response) -> float | None:
    v = r.headers.get("Retry-After")
    try:
        return float(v) if v is not None else None
    except ValueError:  # HTTP-date form: fall back to jittered backoff
        return None


def _get(url: str) -> httpx.Response:
    """GET under the shared EDGAR bucket (8 req/s, burst 2; ADR 022), retrying 403/429/5xx and network errors with
    jittered exponential backoff (or Retry-After). 404 is returned to the caller."""
    def once() -> httpx.Response:
        try:
            r = httpx.get(url, headers={"User-Agent": config.sec_user_agent()}, timeout=30, follow_redirects=True)
        except httpx.HTTPError as e:
            raise ratelimit.Retryable(f"{url}: {e}") from e
        if r.status_code == 404:
            return r
        if r.status_code in (403, 429) or r.status_code >= 500:  # SEC answers 403 when a client exceeds the fair-access rate
            raise ratelimit.Retryable(f"{url} -> {r.status_code}", _retry_after(r))
        r.raise_for_status()
        return r
    try:
        return ratelimit.call_with_backoff(ratelimit.EDGAR, once)
    except ratelimit.Retryable as e:
        raise EdgarUnavailable(str(e)) from e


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


def fetch_submissions(cik: int, *, refresh: bool = False) -> dict:
    return _cached_json(f"submissions:{cik:010d}", f"https://data.sec.gov/submissions/CIK{cik:010d}.json", timedelta(days=7), refresh)


def latest_financial_accession(cik: int) -> str | None:
    """Accession number of the newest 10-K/10-Q-type filing, from a fresh submissions request (one small EDGAR call).
    No stale fallback: if EDGAR is down this raises, so callers never mistake an old answer for 'unchanged'."""
    url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    r = _get(url)
    if r.status_code == 404:
        raise NoFinancials(f"404 for {url}")
    cache.put_raw(f"submissions:{cik:010d}", r.content)
    recent = r.json().get("filings", {}).get("recent", {})
    for form, accn in zip(recent.get("form", []), recent.get("accessionNumber", [])):  # SEC lists newest first
        if form in FINANCIAL_FORMS:
            return accn
    return None


def accessions_in(facts: dict) -> set[str]:
    """Every accession number that contributed a fact to a companyfacts document."""
    return {row["accn"] for ns in facts.get("facts", {}).values() for tag in ns.values()
            for rows in tag.get("units", {}).values() for row in rows if "accn" in row}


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
