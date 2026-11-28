"""Point-in-time helpers for the defaults backtest: nothing here may see data published after the as-of date.

- SEC facts: keep only rows whose `filed` date is on or before as-of (as-reported values, later restatements dropped).
- Prices: last close on or before as-of; forward total return from adjusted closes.
- Beta: same weekly 5y OLS + Blume rule as app/data/beta.py, cut at as-of.
- Macro series (10y Treasury, implied ERP): last value published on or before as-of.
"""
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

STALE_BAR_DAYS = 7  # a close more than a week before the as-of date means no trading (pre-IPO or delisted)
DELIST_GAP_DAYS = 30  # a series whose last bar is this much older than the newest bar in the data has stopped trading (delisted), not just a data gap
DELIST_RETURN = -1.0  # ASSUMPTION: a delisting pays -100% from the last close. Real delisting returns vary (mergers pay out, bankruptcies pay ~-30% to -100%); no delisting-return data is on disk.


def facts_as_of(facts: dict, asof: date) -> dict:
    """Copy of an SEC companyfacts document keeping only rows filed on or before `asof`."""
    cut = asof.isoformat()
    out: dict = {k: v for k, v in facts.items() if k != "facts"}
    out["facts"] = {}
    for ns, tags in facts.get("facts", {}).items():
        kept = {}
        for tag, d in tags.items():
            units = {u: [r for r in rows if r.get("filed", "9999") <= cut] for u, rows in d.get("units", {}).items()}
            units = {u: rows for u, rows in units.items() if rows}
            if units:
                kept[tag] = {**{k: v for k, v in d.items() if k != "units"}, "units": units}
        if kept:
            out["facts"][ns] = kept
    return out


@dataclass
class PriceSeries:
    """Daily bars, oldest first. `close` is split-adjusted (comparable to split-scaled share counts); `adj_close` also adjusts dividends."""
    dates: list[date]
    close: list[float]
    adj_close: list[float]
    splits: list[tuple[date, float]] = field(default_factory=list)

    def _idx(self, d: date) -> int | None:
        i = bisect_right(self.dates, d) - 1
        if i < 0 or (d - self.dates[i]).days > STALE_BAR_DAYS:
            return None
        return i

    def close_on(self, d: date) -> float | None:
        i = self._idx(d)
        return None if i is None else self.close[i]

    def total_return(self, d0: date, d1: date) -> float | None:
        """Dividend-inclusive return from the last bar on/before d0 to the last bar on/before d1; None if either side has no recent bar."""
        i, j = self._idx(d0), self._idx(d1)
        if i is None or j is None or j <= i:
            return None
        return self.adj_close[j] / self.adj_close[i] - 1


def forward_return(s: "PriceSeries", d0: date, d1: date, data_end: date) -> tuple[float | None, str]:
    """(return, status): 'ok'; 'delisted' (last bar > DELIST_GAP_DAYS before `data_end`, so the holder takes DELIST_RETURN
    from the last close, a terminal loss, not a missing value); or 'missing' (None: no usable bars, horizon not reached)."""
    r = s.total_return(d0, d1)
    if r is not None:
        return r, "ok"
    i = s._idx(d0)
    if i is not None and s._idx(d1) is None and d1 <= data_end and (data_end - s.dates[-1]).days > DELIST_GAP_DAYS and s.dates[-1] < d1:
        return s.adj_close[-1] / s.adj_close[i] * (1 + DELIST_RETURN) - 1, "delisted"
    return None, "missing"


def weekly_returns(s: PriceSeries, asof: date, years: int) -> pd.Series:
    lo = asof - timedelta(days=round(365.25 * years) + 7)
    ser = pd.Series({pd.Timestamp(d): a for d, a in zip(s.dates, s.adj_close) if lo <= d <= asof}).sort_index()
    return ser.resample("W-FRI").last().dropna().pct_change().dropna()


def beta_as_of(stock: PriceSeries, market: PriceSeries, asof: date, *, years: int = 5, min_obs: int = 104) -> float | None:
    """Blume-adjusted weekly beta over the `years` before `asof` (1%/99% clipped, as in app/data/beta.py); None if too little history."""
    df = pd.concat([weekly_returns(stock, asof, years), weekly_returns(market, asof, years)], axis=1, join="inner").dropna()
    if len(df) < min_obs:
        return None
    df.columns = ["s", "m"]
    df = df.clip(df.quantile(0.01), df.quantile(0.99), axis=1)
    raw = df.s.cov(df.m) / df.m.var()
    return 0.67 * float(raw) + 0.33


def value_on(series: list[tuple[date, float]], d: date) -> float | None:
    """Last value dated on or before d (series sorted by date)."""
    i = bisect_right([x[0] for x in series], d) - 1
    return series[i][1] if i >= 0 else None
