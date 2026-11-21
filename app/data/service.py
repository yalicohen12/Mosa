"""get_fundamentals orchestrator: resolve -> cache check -> fetch -> normalize -> store."""
import logging
from datetime import timedelta

from app import config
from app.data import cache, edgar, normalize
from app.data.errors import DataError
from app.data.models import Flag, Fundamentals

log = logging.getLogger(__name__)
TTL = timedelta(hours=24)


def _stored(ticker: str) -> Fundamentals | None:
    with cache.db() as con:
        r = con.execute("SELECT payload, normalizer_version FROM fundamentals WHERE ticker=?", (ticker,)).fetchone()
    if r and r[1] == config.NORMALIZER_VERSION:
        return Fundamentals.model_validate_json(r[0])
    return None


def _store(f: Fundamentals) -> None:
    with cache.db() as con:
        con.execute("INSERT OR REPLACE INTO fundamentals VALUES (?,?,?,?,?)",
                    (f.ticker, f.model_dump_json(), f.latest_filing.isoformat(), config.NORMALIZER_VERSION, f.as_of.isoformat()))


def get_fundamentals(ticker: str, *, refresh: bool = False) -> Fundamentals:
    ticker = ticker.upper()
    cik, name = edgar.resolve_ticker(ticker)
    key = f"companyfacts:{cik:010d}"
    stored = _stored(ticker)
    if stored and not refresh and cache.is_fresh(key, TTL):
        return stored  # within 24h: zero network calls
    download = refresh or not cache.is_fresh(key, TTL)  # else the raw file is fresh (e.g. a normalizer upgrade): reuse it
    accn = _latest_accession(cik) if download else None
    if stored and accn is not None and accn == cache.marker(key):
        cache.touch(key)  # no new 10-K/10-Q since the stored facts: one submissions request instead of a multi-MB download
        stored.as_of = cache.now()  # "checked" time shown in the freshness strip
        _store(stored)
        return stored
    try:
        facts = edgar.fetch_companyfacts(cik, refresh=download)
    except DataError:
        if stored:
            stored.quality.flags.append(Flag(code="stale_data:edgar", severity="warn", message="refresh failed, serving cache"))
            return stored
        raise
    if accn is not None and accn in edgar.accessions_in(facts):
        cache.set_marker(key, accn)  # only once companyfacts includes that filing (it can lag submissions by minutes)
    stale = not cache.is_fresh(key, TTL)  # fetch fell back to an old raw file
    f = normalize.normalize(facts, ticker=ticker, cik=cik, name=name, sic=_sic(cik))
    if stale:
        f.quality.flags.append(Flag(code="stale_data:edgar", severity="warn", message="refresh failed, serving cache"))
    else:
        _store(f)  # ponytail: no separate "same filed -> only bump fetched_at" shortcut; renormalizing is cheap
    return f


def _latest_accession(cik: int) -> str | None:
    """Newest financial filing for change detection; None if EDGAR can't say (then we fall back to a full fetch)."""
    try:
        return edgar.latest_financial_accession(cik)
    except DataError:
        return None


def _sic(cik: int) -> int | None:
    try:
        s = edgar.fetch_submissions(cik).get("sic")
        return int(s) if s else None
    except DataError:
        return None
