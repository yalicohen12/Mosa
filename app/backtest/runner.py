"""Evaluate the shipped default assumptions for one company at one past date, using only data available then.

No I/O: callers pass the raw SEC facts, price series and macro series (see app/jobs/backtest.py for the loaders).
"""
from dataclasses import dataclass, field
from datetime import date

from app.backtest.pit import PriceSeries, beta_as_of, facts_as_of, forward_return, value_on
from app.data.errors import NoFinancials
from app.data.industry_map import industry_row
from app.data.normalize import normalize
from app.engine import montecarlo
from app.engine.dcf import value
from app.engine.defaults import MacroInputs, derive_assumptions, scenarios
from app.engine.errors import Unsupported
from app.engine.inputs import base_from_fundamentals

BLEND = {"bear": 0.25, "base": 0.50, "bull": 0.25}  # same weights as the API's scenario-weighted value
ERP_FALLBACK = 0.045
STALE_FILING_DAYS = 400  # latest fiscal year must end within ~13 months of the as-of date


class Skip(Exception):
    """The company cannot be valued at this date (reason in the message); counted, not an error."""


@dataclass
class CompanyData:
    ticker: str
    cik: int
    sic: int | None
    facts: dict  # full SEC companyfacts document; filtered to the as-of date here
    prices: PriceSeries


@dataclass
class MarketData:
    index: PriceSeries  # total-return benchmark (SPY)
    rf: list[tuple[date, float]]  # 10y Treasury, decimal, by observation date
    erp: list[tuple[date, float]]  # implied ERP, decimal, by publication date
    industry: dict = field(default_factory=dict)  # Damodaran industry table (name -> IndustryRow); today's, so industry beta/multiple carry mild look-ahead


def sector(sic: int | None) -> str:
    """Coarse sector from SIC, for bias reporting only."""
    if sic is None:
        return "Unknown"
    s3, s2 = sic // 10, sic // 100
    if s2 in (13, 29):
        return "Energy"
    if s3 in (283, 384, 385) or s2 == 80:
        return "Health care"
    if s3 in (357, 366, 367, 369, 381, 382) or s2 == 73:
        return "Technology"
    if s2 == 48:
        return "Communication"
    if s2 == 49:
        return "Utilities"
    if s2 in (10, 12, 14, 24, 26, 28, 32, 33):
        return "Materials"
    if s2 in (20, 21):
        return "Consumer staples"
    if 52 <= s2 <= 59 or s2 in (22, 23, 25, 27, 31, 39, 70, 72, 78, 79) or s3 == 371:
        return "Consumer discretionary"
    if 34 <= s2 <= 38 or 40 <= s2 <= 47 or s2 in (15, 16, 17, 30, 50, 51, 87):
        return "Industrials"
    return "Other"


def _add_years(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + n, day=28)


def evaluate(c: CompanyData, m: MarketData, asof: date, *, horizons: tuple[int, ...] = (1, 3, 5), mc_n: int = 2000) -> dict:
    """One backtest observation. Raises Skip when the company has no usable point-in-time valuation."""
    try:
        f = normalize(facts_as_of(c.facts, asof), ticker=c.ticker, cik=c.cik, sic=c.sic, today=asof)
    except NoFinancials as e:
        raise Skip(f"no US-GAAP facts by {asof}") from e
    if f.sector_model != "fcff":
        raise Skip(f"model {f.sector_model}")
    if not f.annual or (asof - f.annual[-1].period.end).days > STALE_FILING_DAYS:
        raise Skip("no fiscal year reported in the prior 13 months")
    price = c.prices.close_on(asof)
    if price is None:
        raise Skip("no price at as-of")
    try:
        base = base_from_fundamentals(f, price, c.prices.splits, market_cap=None)
    except Unsupported as e:
        raise Skip(str(e)) from e
    if any("cover-page" in w for w in base.warnings):  # multi-class filers (V) report no total diluted count; the cover page lists one class, and a past market cap to check it against is not available
        raise Skip("share count unreliable: no diluted count in the filings, cover page may list only one share class")
    rf = value_on(m.rf, asof)
    if rf is None:
        raise Skip("no risk-free rate")
    erp = value_on(m.erp, asof) or ERP_FALLBACK
    beta = beta_as_of(c.prices, m.index, asof)
    macro = MacroInputs(risk_free=rf, erp=erp, beta_adjusted=beta)
    if (ind := industry_row(m.industry, None, c.sic)) is not None:  # SIC only: Yahoo's industry is not point-in-time
        macro.industry_beta, macro.industry_ev_ebitda = ind.unlevered_beta, ind.ev_ebitda
    try:
        a, _prov, _dq, anchors = derive_assumptions(f, macro, base)
        sc = scenarios(a, anchors)
        vals = {k: value(base, getattr(sc, k), reverse=False, as_of=asof).value_per_share for k in BLEND}
    except (Unsupported, ValueError) as e:  # assumption validation failures (e.g. WACC too close to g)
        raise Skip(f"valuation failed: {e}") from e
    vals["blended"] = sum(vals[k] * w for k, w in BLEND.items())
    prob = None
    if mc_n > 0:  # 0 = skip (the value-history chart needs only the values)
        try:
            prob = montecarlo.run(base, sc.base, n=mc_n, seed=42, breakeven=False).prob_above_price
        except (ValueError, ArithmeticError):
            prob = None
    row = {"ticker": c.ticker, "asof": asof.isoformat(), "sector": sector(c.sic), "sic": c.sic, "price": price,
           **{k: vals[k] for k in ("bear", "base", "bull", "blended")},
           "ratio_base": vals["base"] / price, "ratio_blended": vals["blended"] / price, "prob_above_price": prob,
           "wacc": a.wacc, "beta": beta, "rf": rf, "erp": erp, "growth_y1": a.revenue_growth_y1,
           "margin_target": a.ebit_margin_target, "terminal_growth": a.terminal_growth,
           "fy_end": f.annual[-1].period.end.isoformat()}
    for h in horizons:
        end = _add_years(asof, h)
        r, status = forward_return(c.prices, asof, end, m.index.dates[-1])  # delisted names take a terminal loss instead of dropping out
        mk = m.index.total_return(asof, end)
        row[f"ret_{h}y"], row[f"mkt_{h}y"], row[f"status_{h}y"] = r, mk, status
        row[f"excess_{h}y"] = (r - mk) if r is not None and mk is not None else None
        p_end = c.prices.close_on(end)
        row[f"in_band_{h}y"] = (vals["bear"] <= p_end <= vals["bull"]) if p_end is not None else None
    return row
