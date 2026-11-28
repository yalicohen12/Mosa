"""Market rates beyond the 10y risk-free (#109): the Treasury curve, 10y breakeven inflation and the Baa credit spread.

One FRED request returns every series as columns. If FRED is down, the curve falls back to the US Treasury's daily
par-yield CSV; the breakeven and the Baa spread have no free fallback and fall back to the last cached value, else None.
Values are cached daily in the `macro` table under `fred:<SERIES>` / `treasury:<tenor>`. Nothing here raises: rates are
context (provenance, warnings, cross-checks), never a precondition for a valuation.

Licensing: the Treasury series and T10YIE are public domain (citation requested). BAA10Y is derived from Moody's,
a copyrighted third-party series on FRED: each install fetches it for its own use and Mosa never redistributes it
(see docs/data/licensing.md).
"""
import csv
import io
import logging
from datetime import date, datetime, timedelta

import httpx

from app.core import observability as obs
from app.data import cache
from app.data.models import Flag, RatePoint, Rates

log = logging.getLogger(__name__)
CURVE = {"DGS1": "1y", "DGS5": "5y", "DGS10": "10y", "DGS20": "20y", "DGS30": "30y"}
SERIES = [*CURVE, "T10YIE", "BAA10Y"]
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + ",".join(SERIES)
TREASURY_URL = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/all/{ym}"
                "?type=daily_treasury_yield_curve&field_tdr_date_value_month={ym}&page&_format=csv")
TREASURY_COLS = {"1 Yr": "1y", "5 Yr": "5y", "10 Yr": "10y", "20 Yr": "20y", "30 Yr": "30y"}
TTL = timedelta(days=1)


def parse_fred_multi(text: str) -> dict[str, tuple[date, float]]:
    """FRED multi-series CSV -> {series: (date, decimal)} using each column's last non-blank, non-'.' value."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return {}
    head, out = rows[0], {}
    for row in rows[1:]:
        for i, sid in enumerate(head[1:], start=1):
            v = row[i].strip() if i < len(row) else ""
            if v not in ("", "."):
                out[sid] = (date.fromisoformat(row[0]), round(float(v) / 100, 6))
    return out


def parse_treasury(text: str) -> dict[str, tuple[date, float]]:
    """Treasury daily par-yield CSV (newest row first) -> {tenor: (date, decimal)} from the newest complete row."""
    for row in csv.DictReader(io.StringIO(text)):
        vals = {t: row.get(col, "").strip() for col, t in TREASURY_COLS.items()}
        if all(vals.values()):
            d = datetime.strptime(row["Date"], "%m/%d/%Y").date()
            return {t: (d, round(float(v) / 100, 6)) for t, v in vals.items()}
    return {}


def fetch_fred() -> dict[str, tuple[date, float]]:
    with obs.timed_upstream("fred") as up:
        r = up.done(httpx.get(FRED_URL, timeout=30, follow_redirects=True))  # FRED stalls on custom User-Agents; httpx default works
    r.raise_for_status()
    return parse_fred_multi(r.text)


def fetch_treasury(today: date | None = None) -> dict[str, tuple[date, float]]:
    today = today or date.today()
    for d in (today, today.replace(day=1) - timedelta(days=1)):  # early in a month the current file can be empty
        with obs.timed_upstream("treasury") as up:
            r = up.done(httpx.get(TREASURY_URL.format(ym=d.strftime("%Y%m")), timeout=30, follow_redirects=True))
        r.raise_for_status()
        if got := parse_treasury(r.text):
            return got
    return {}


def _read(key: str) -> tuple[float, date, datetime] | None:
    with cache.db() as con:
        row = con.execute("SELECT value, as_of, fetched_at FROM macro WHERE key=?", (key,)).fetchone()
    return (row[0], date.fromisoformat(row[1]), datetime.fromisoformat(row[2])) if row else None


def _write(key: str, val: float, as_of: date) -> None:
    with cache.db() as con:
        con.execute("INSERT OR REPLACE INTO macro VALUES (?,?,?,?)", (key, val, as_of.isoformat(), cache.now().isoformat()))


def get_rates() -> Rates:
    flags: list[Flag] = []
    keys = [f"fred:{s}" for s in SERIES]
    cached = {k: _read(k) for k in keys}
    fresh = all(c and c[2] > cache.now() - TTL for c in cached.values())
    fred: dict[str, tuple[date, float]] = {}
    treasury: dict[str, tuple[date, float]] = {}
    if not fresh:
        try:
            fred = fetch_fred()
            for sid, (d, v) in fred.items():
                _write(f"fred:{sid}", v, d)
        except Exception as e:  # noqa: BLE001 - any network/parse failure falls back
            log.warning("FRED rates refresh failed: %s", e)
            flags.append(Flag(code="stale_data:fred_rates", severity="info", message=f"FRED unavailable: {e}"))
            try:
                treasury = fetch_treasury()
                for t, (d, v) in treasury.items():
                    _write(f"treasury:{t}", v, d)
            except Exception as e2:  # noqa: BLE001
                log.warning("Treasury curve fallback failed: %s", e2)

    def point(sid: str) -> RatePoint | None:
        if sid in fred:
            d, v = fred[sid]
            return RatePoint(value=v, as_of=d, source=f"FRED {sid}")
        if c := _read(f"fred:{sid}"):
            return RatePoint(value=c[0], as_of=c[1], source=f"FRED {sid}")
        return None

    curve: dict[str, RatePoint] = {}
    for sid, tenor in CURVE.items():
        p = point(sid)
        if p is None and tenor in treasury:
            d, v = treasury[tenor]
            p = RatePoint(value=v, as_of=d, source=f"US Treasury par yield {tenor}")
        if p is None and (c := _read(f"treasury:{tenor}")):
            p = RatePoint(value=c[0], as_of=c[1], source=f"US Treasury par yield {tenor}")
        if p is not None:
            curve[tenor] = p
    return Rates(curve=curve, breakeven_10y=point("T10YIE"), baa_spread=point("BAA10Y"), flags=flags)
