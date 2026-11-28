"""Macro inputs: FRED 10y Treasury (cached daily) and Damodaran tables (CSV files dropped by the user).

Expected files in DATA_DIR/damodaran/ (header row required, rates as decimals: 0.045 = 4.5%):
  erp.csv       columns: year, erp                      (last row by year wins; assumed published 1 Jan of `year`)
  industry.csv  columns: industry, unlevered_beta, operating_margin, ev_ebitda, pe   (blank cells = missing)
"""
import csv
import io
import logging
from datetime import date, datetime, timedelta

import httpx

from app import config
from app.core import observability as obs
from app.data import cache
from app.data.errors import MacroUnavailable
from app.data.models import Flag, IndustryRow, Macro

log = logging.getLogger(__name__)
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
ERP_DEFAULT = 0.045


def parse_fred(text: str) -> tuple[date, float]:
    """Last non-blank, non-'.' row of the FRED CSV -> (date, rate as decimal)."""
    last = None
    for row in list(csv.reader(io.StringIO(text)))[1:]:
        if len(row) >= 2 and row[1].strip() not in ("", "."):
            last = (date.fromisoformat(row[0]), float(row[1]) / 100)
    if last is None:
        raise ValueError("no observations in FRED response")
    return last


def fetch_fred_dgs10() -> tuple[date, float]:
    with obs.timed_upstream("fred") as up:
        r = up.done(httpx.get(FRED_URL, timeout=30, follow_redirects=True))  # FRED stalls on custom User-Agents; httpx default works
    r.raise_for_status()
    return parse_fred(r.text)


def _num(s):
    s = (s or "").strip()
    return float(s) if s else None


def load_damodaran() -> tuple[float | None, int | None, dict[str, IndustryRow]]:
    """-> (erp, erp_year, industry table); missing files give None / empty."""
    d = config.DATA_DIR / "damodaran"
    erp = year = None
    if (d / "erp.csv").exists():
        rows = list(csv.DictReader((d / "erp.csv").open()))
        if rows:
            r = max(rows, key=lambda r: int(r["year"]))
            erp, year = float(r["erp"]), int(r["year"])
    ind = {}
    if (d / "industry.csv").exists():
        for r in csv.DictReader((d / "industry.csv").open()):
            ind[r["industry"]] = IndustryRow(name=r["industry"], **{k: _num(r.get(k)) for k in
                                             ("unlevered_beta", "operating_margin", "ev_ebitda", "pe")})
    return erp, year, ind


def get_macro() -> Macro:
    flags: list[Flag] = []
    with cache.db() as con:
        row = con.execute("SELECT value, as_of, fetched_at FROM macro WHERE key='rf_10y'").fetchone()
    if row and datetime.fromisoformat(row[2]) > cache.now() - timedelta(days=1):
        rf, rf_date = row[0], date.fromisoformat(row[1])
    else:
        try:
            rf_date, rf = fetch_fred_dgs10()
            with cache.db() as con:
                con.execute("INSERT OR REPLACE INTO macro VALUES ('rf_10y',?,?,?)",
                            (rf, rf_date.isoformat(), cache.now().isoformat()))
        except Exception as e:
            if not row:
                raise MacroUnavailable(f"FRED fetch failed and no cache: {e}") from e
            log.warning("FRED refresh failed: %s", e)
            rf, rf_date = row[0], date.fromisoformat(row[1])
            flags.append(Flag(code="stale_data:fred", severity="warn", message=str(e)))
    erp, year, ind = load_damodaran()
    if erp is None:
        erp = ERP_DEFAULT
        flags.append(Flag(code="erp_default", severity="warn", message=f"no Damodaran erp.csv; using {ERP_DEFAULT}"))
    # ponytail: 'year' is treated as published 1 Jan; stale after 15 months (~457 days)
    elif date.today() > date(year, 1, 1) + timedelta(days=457):
        flags.append(Flag(code="macro_stale", severity="warn", message=f"Damodaran ERP is from {year}"))
    return Macro(rf_10y=rf, rf_date=rf_date, erp=erp, erp_year=year, industry=ind, flags=flags)
