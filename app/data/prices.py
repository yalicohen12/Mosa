"""Daily prices via yfinance (unofficial; cached in SQLite price_bar/price_meta)."""
import json
import logging
from datetime import date, datetime, timedelta

import pandas as pd
import yfinance as yf

from app.data import cache, yahoo
from app.data.errors import PriceUnavailable
from app.data.models import Bar, Flag, PriceHistory

log = logging.getLogger(__name__)
COLS = ["open", "high", "low", "close", "adj_close", "volume"]


def _history(ticker: str, **kw) -> pd.DataFrame:
    return yahoo.call(lambda: yf.Ticker(ticker).history(auto_adjust=False, actions=True, **kw))


def _split_actions(ticker: str) -> list:
    """Yahoo's split list. `history()` can already be adjusted for a split dated after its last bar (e.g. today) without a row for it."""
    try:
        sp = yahoo.call(lambda: yf.Ticker(ticker).splits)
        return [(pd.Timestamp(i).date(), float(v)) for i, v in sp.items() if v and v == v]
    except Exception as e:  # unofficial API; the history-derived splits still apply
        log.warning("split list failed for %s: %s", ticker, e)
        return []


def _info(ticker: str) -> dict:
    return yahoo.call(lambda: yf.Ticker(ticker).info)


def _frame(raw: pd.DataFrame) -> tuple[pd.DataFrame, list, list]:
    """yfinance frame -> (bars indexed by date, splits, dividends)."""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=COLS), [], []
    df = raw.copy()
    df.index = [pd.Timestamp(i).date() for i in df.index]
    df = df[~df.index.duplicated(keep="last")]
    bars = df.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close",
                              "Adj Close": "adj_close", "Volume": "volume"})[COLS].dropna(subset=["close", "adj_close"])
    acts = lambda c: [(d, float(v)) for d, v in df[c].items() if v and v == v] if c in df else []
    return bars, acts("Stock Splits"), acts("Dividends")


def _load(ticker: str):
    with cache.db() as con:
        rows = con.execute("SELECT date,open,high,low,close,adj_close,volume FROM price_bar WHERE ticker=? ORDER BY date",
                           (ticker,)).fetchall()
        meta = con.execute("SELECT splits,dividends,sector,industry,market_cap,fetched_at FROM price_meta WHERE ticker=?",
                           (ticker,)).fetchone()
    if not rows or not meta:
        return None
    return rows, meta


def _acts(s: str) -> list[tuple[date, float]]:
    return [(date.fromisoformat(d), v) for d, v in json.loads(s or "[]")]


def _build(ticker, rows, meta, flags=()) -> PriceHistory:
    bars = [Bar(date=date.fromisoformat(r[0]), **dict(zip(COLS, r[1:]))) for r in rows]
    return PriceHistory(ticker=ticker, bars=bars, splits=_acts(meta[0]), dividends=_acts(meta[1]),
                        last_price=bars[-1].close, last_date=bars[-1].date,
                        sector=meta[2], industry=meta[3], market_cap=meta[4], flags=list(flags))


def _last_weekday(today: date) -> date:
    # ponytail: ignores NYSE holidays; a holiday just causes one extra (cheap) refetch per hour
    while today.weekday() > 4:
        today -= timedelta(days=1)
    return today


def _store(ticker, bars, splits, dividends, info, replace):
    with cache.db() as con:
        if replace:
            con.execute("DELETE FROM price_bar WHERE ticker=?", (ticker,))
        con.executemany("INSERT OR REPLACE INTO price_bar VALUES (?,?,?,?,?,?,?,?)",
                        [(ticker, d.isoformat(), *[float(r[c]) for c in COLS]) for d, r in bars.iterrows()])
        con.execute("INSERT OR REPLACE INTO price_meta VALUES (?,?,?,?,?,?,?)",
                    (ticker, json.dumps([(d.isoformat(), v) for d, v in sorted(splits)]),
                     json.dumps([(d.isoformat(), v) for d, v in sorted(dividends)]),
                     info.get("sector"), info.get("industry"), info.get("market_cap"), cache.now().isoformat()))


def _meta_info(ticker, old) -> dict:
    try:
        i = _info(ticker)
        return {"sector": i.get("sector"), "industry": i.get("industry"), "market_cap": i.get("marketCap")}
    except Exception as e:  # non-fatal per spec
        log.info("yfinance info failed for %s: %s", ticker, e)
        return {"sector": old[2], "industry": old[3], "market_cap": old[4]} if old else {}


def get_prices(ticker: str, *, refresh: bool = False) -> PriceHistory:
    ticker = ticker.upper()
    cached = _load(ticker)
    if cached and not refresh:
        rows, meta = cached
        fresh = datetime.fromisoformat(meta[5]) > cache.now() - timedelta(hours=1)
        # ponytail: a cached same-day bar may be intraday; the 1h TTL does not apply once last_date is current
        if fresh or date.fromisoformat(rows[-1][0]) >= _last_weekday(date.today()):
            return _build(ticker, rows, meta)
    try:
        if cached:
            last = date.fromisoformat(cached[0][-1][0])
            bars, splits, divs = _frame(_history(ticker, start=(last - timedelta(days=5)).isoformat()))
            splits = sorted(set(splits) | set(_split_actions(ticker)))
            known = set(_acts(cached[1][0])) | set(_acts(cached[1][1]))
            full = bars.empty or bool((set(splits) | set(divs)) - known)
        else:
            full = True
        if full:
            bars, splits, divs = _frame(_history(ticker, period="10y"))
            splits = sorted(set(splits) | set(_split_actions(ticker)))
            if bars.empty:
                raise PriceUnavailable(f"no price data for {ticker}")
            info = _meta_info(ticker, cached and cached[1])
            _store(ticker, bars, splits, divs, info, replace=True)
        else:
            splits = sorted(set(splits) | set(_acts(cached[1][0])))
            divs = sorted(set(divs) | set(_acts(cached[1][1])))
            info = {"sector": cached[1][2], "industry": cached[1][3], "market_cap": cached[1][4]}
            _store(ticker, bars, splits, divs, info, replace=False)
    except Exception as e:
        if cached:
            log.warning("price refresh failed for %s: %s", ticker, e)
            return _build(ticker, *cached, flags=[Flag(code="stale_data:yfinance", severity="warn", message=str(e))])
        if isinstance(e, PriceUnavailable):
            raise
        raise PriceUnavailable(f"{ticker}: {e}") from e
    return _build(ticker, *_load(ticker))


def get_spy() -> PriceHistory:
    return get_prices("SPY")
