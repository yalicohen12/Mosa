from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from app import config
from app.data import beta, cache, macro, prices
from app.data.errors import InsufficientHistory, MacroUnavailable, PriceUnavailable
from app.data.models import Bar, PriceHistory


def yf_frame(start, n, base=100.0, actions=None):
    idx = pd.bdate_range(start, periods=n, tz="America/New_York")
    c = base + np.arange(n, dtype=float)
    df = pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Adj Close": c, "Volume": 1e6,
                       "Dividends": 0.0, "Stock Splits": 0.0}, index=idx)
    for i, (col, v) in (actions or {}).items():
        df.iloc[i, df.columns.get_loc(col)] = v
    return df


@pytest.fixture
def yf(monkeypatch):
    calls = []
    state = {"frames": [], "info": {"sector": "Tech", "industry": "HW", "marketCap": 5e9}}

    def hist(t, **kw):
        calls.append(kw)
        f = state["frames"].pop(0)
        if isinstance(f, Exception):
            raise f
        return f
    monkeypatch.setattr(prices, "_history", hist)
    monkeypatch.setattr(prices, "_info", lambda t: state["info"])
    state["splits"] = []  # Yahoo's separate split list
    monkeypatch.setattr(prices, "_split_actions", lambda t: state["splits"])
    state["calls"] = calls
    return state


def age_cache():  # make the cached entry look old and stale
    with cache.db() as con:
        con.execute("UPDATE price_meta SET fetched_at='2000-01-01T00:00:00+00:00'")


def test_prices_full_fetch_and_cache(yf):
    yf["frames"] = [yf_frame("2020-01-01", 50, actions={3: ("Dividends", 0.5), 10: ("Stock Splits", 2.0)})]
    p = prices.get_prices("aapl")
    assert yf["calls"] == [{"period": "10y"}]
    assert len(p.bars) == 50 and p.last_price == 149.0 and p.sector == "Tech" and p.market_cap == 5e9
    assert p.dividends[0][1] == 0.5 and p.splits[0][1] == 2.0
    assert prices.get_prices("AAPL").last_date == p.last_date  # served from cache, no 2nd fetch


def test_prices_incremental_then_split_full_refetch(yf):
    yf["frames"] = [yf_frame("2020-01-01", 50)]
    prices.get_prices("AAPL")
    age_cache()
    # incremental: overlap of 5 bars + 3 new, no actions
    yf["frames"] = [yf_frame("2020-03-04", 8, base=145.0)]
    p = prices.get_prices("AAPL")
    assert "start" in yf["calls"][-1] and len(p.bars) == 53
    # split in the new data -> full refetch
    age_cache()
    yf["frames"] = [yf_frame("2020-03-12", 5, actions={4: ("Stock Splits", 4.0)}), yf_frame("2020-01-01", 60)]
    p = prices.get_prices("AAPL")
    assert yf["calls"][-1] == {"period": "10y"} and len(p.bars) == 60


def test_prices_stale_on_error_and_empty(yf):
    yf["frames"] = [pd.DataFrame()]
    with pytest.raises(PriceUnavailable):
        prices.get_prices("ZZZZ")
    yf["frames"] = [yf_frame("2020-01-01", 10)]
    prices.get_prices("AAPL")
    age_cache()
    yf["frames"] = [RuntimeError("boom")]
    p = prices.get_prices("AAPL")
    assert [f.code for f in p.flags] == ["stale_data:yfinance"] and len(p.bars) == 10


FRED = "observation_date,DGS10\n2026-11-17,4.10\n2026-11-18,.\n2026-11-19,4.25\n2026-11-20,\n"


def test_parse_fred():
    assert macro.parse_fred(FRED) == (date(2026, 11, 19), 0.0425)
    with pytest.raises(ValueError):
        macro.parse_fred("observation_date,DGS10\n2026-11-20,.\n")


def test_macro_default_erp_and_cache(monkeypatch):
    n = []
    monkeypatch.setattr(macro, "fetch_fred_dgs10", lambda: n.append(1) or (date(2026, 11, 19), 0.0425))
    m = macro.get_macro()
    assert m.rf_10y == 0.0425 and m.erp == 0.045 and [f.code for f in m.flags] == ["erp_default"]
    macro.get_macro()
    assert len(n) == 1  # daily cache
    with cache.db() as con:
        con.execute("UPDATE macro SET fetched_at='2000-01-01T00:00:00+00:00'")
    monkeypatch.setattr(macro, "fetch_fred_dgs10", lambda: 1 / 0)
    assert "stale_data:fred" in [f.code for f in macro.get_macro().flags]


def test_macro_no_rf_no_cache(monkeypatch):
    monkeypatch.setattr(macro, "fetch_fred_dgs10", lambda: 1 / 0)
    with pytest.raises(MacroUnavailable):
        macro.get_macro()


def test_damodaran_files_and_stale(monkeypatch):
    monkeypatch.setattr(macro, "fetch_fred_dgs10", lambda: (date(2026, 11, 19), 0.04))
    d = config.DATA_DIR / "damodaran"
    d.mkdir()
    (d / "erp.csv").write_text(f"year,erp\n2020,0.055\n{date.today().year},0.046\n")
    (d / "industry.csv").write_text("industry,unlevered_beta,operating_margin,ev_ebitda,pe\nSoftware,1.1,0.25,,30\n")
    m = macro.get_macro()
    assert m.erp == 0.046 and m.erp_year == date.today().year and not m.flags
    assert m.industry["Software"].unlevered_beta == 1.1 and m.industry["Software"].ev_ebitda is None
    (d / "erp.csv").write_text("year,erp\n2020,0.055\n")
    assert [f.code for f in macro.get_macro().flags] == ["macro_stale"]


def mk(idx, rets, ticker):
    px = 100 * np.cumprod(1 + rets)
    bars = [Bar(date=d.date(), open=p, high=p, low=p, close=p, adj_close=p, volume=1) for d, p in zip(idx, px)]
    return PriceHistory(ticker=ticker, bars=bars, last_price=px[-1], last_date=bars[-1].date)


def patch_prices(monkeypatch, idx, m, s):
    monkeypatch.setattr(beta, "get_prices", lambda t: mk(idx, s, t))
    monkeypatch.setattr(beta, "get_spy", lambda: mk(idx, m, "SPY"))


def test_beta_weekly_known_slope(monkeypatch):
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2019-01-01", periods=5 * 262)
    # constant within each week so weekly returns are exactly 5-day moves; use a weekly-driven construction
    wk = rng.normal(0, 0.02, len(idx) // 5 + 2)
    m = np.zeros(len(idx))
    m[4::5] = wk[:len(m[4::5])]
    s = 1.3 * m + np.where(m != 0, rng.normal(0, 0.002, len(m)), 0)
    patch_prices(monkeypatch, idx, m, s)
    b = beta.compute_beta("X")
    assert b.method.startswith("weekly") and b.n_obs >= 104
    assert abs(b.raw - 1.3) < 0.01
    assert b.adjusted == pytest.approx(0.67 * b.raw + 0.33)
    assert 0.9 < b.r2 <= 1


def test_beta_monthly_fallback_and_insufficient(monkeypatch):
    rng = np.random.default_rng(2)
    # 350 bdays = ~70 weeks (<104) and ~16 months (<36) -> insufficient
    idx = pd.bdate_range("2024-01-01", periods=350)
    m = rng.normal(0, 0.01, len(idx))
    patch_prices(monkeypatch, idx, m, 0.8 * m)
    with pytest.raises(InsufficientHistory):
        beta.compute_beta("X")
    # monthly fallback: one bar per month-end, so weekly has <104 obs
    idx = pd.date_range("2021-01-31", periods=48, freq="ME")
    m = rng.normal(0, 0.04, 48)
    patch_prices(monkeypatch, idx, m, 1.2 * m)
    b = beta.compute_beta("X")
    assert b.method.startswith("monthly") and abs(b.raw - 1.2) < 0.01


def test_split_only_in_split_list_is_picked_up(yf):
    # split dated after the last bar: history() is adjusted but has no row for it; the split list does
    yf["frames"] = [yf_frame(date(2024, 1, 1), 10)]
    yf["splits"] = [(date(2030, 1, 1), 8.0)]
    p = prices.get_prices("ABC")
    assert (date(2030, 1, 1), 8.0) in p.splits
