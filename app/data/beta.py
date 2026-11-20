"""Beta vs SPY from cached adjusted closes."""
import pandas as pd

from app.data.errors import InsufficientHistory
from app.data.models import BetaResult
from app.data.prices import get_prices, get_spy


def _rets(bars, rule: str) -> pd.Series:
    s = pd.Series({pd.Timestamp(b.date): b.adj_close for b in bars}).sort_index()
    return s.resample(rule).last().dropna().pct_change().dropna()


def compute_beta(ticker: str, *, years: int = 5) -> BetaResult:
    stock, spy = get_prices(ticker).bars, get_spy().bars
    cutoff = pd.Timestamp(stock[-1].date) - pd.DateOffset(years=years)
    # ponytail: partial final week/month is included as-is
    for rule, label, min_obs in (("W-FRI", "weekly", 104), ("ME", "monthly", 36)):
        df = pd.concat([_rets(stock, rule), _rets(spy, rule)], axis=1, join="inner").dropna()
        df.columns = ["s", "m"]
        df = df[df.index > cutoff]
        if len(df) >= min_obs:
            break
    else:
        raise InsufficientHistory(f"{ticker}: {len(df)} monthly obs in {years}y (need {min_obs})")
    df = df.clip(df.quantile(0.01), df.quantile(0.99), axis=1)
    raw = df.s.cov(df.m) / df.m.var()
    return BetaResult(raw=float(raw), adjusted=0.67 * float(raw) + 0.33, r2=float(df.s.corr(df.m) ** 2),
                      n_obs=len(df), window=(df.index[0].date(), df.index[-1].date()), method=f"{label}_{years}y_ols_blume")
