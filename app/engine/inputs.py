"""The only engine module that reads Fundamentals. Converts USD -> USD millions, shares -> millions."""
from dataclasses import dataclass

import numpy as np

from app.engine.errors import Unsupported
from app.engine.fundamentals import Fundamentals

# assumed tax on non-traded investments: much of their carrying value is untaxed gain and cost basis is not used
OTHER_INVESTMENT_TAX = 0.21


@dataclass(frozen=True)
class BaseInputs:  # $M / M shares
    revenue_ttm: float
    fiscal_year_end: int  # calendar year of the last reported FY end
    debt: float
    leases: float
    minorities: float
    preferred: float
    cash: float
    diluted_shares: float
    price: float | None = None
    ticker: str = ""
    warnings: tuple[str, ...] = ()
    # Dispersion of the company's own reported history (population sd over the annual periods, >= 3 observations);
    # None when the history is too short. Used to size Monte Carlo widths (ADR 023).
    equity_investments: float = 0.0  # stakes outside EBIT, added to equity: equity-method at book + other investments after tax
    pension_deficit: float = 0.0     # pre-tax net pension + retiree-medical liability (>= 0); the engine deducts it after tax
    growth_vol: float | None = None   # annual revenue growth
    margin_vol: float | None = None   # annual EBIT margin
    # median EBIT margin over the last seven fiscal years (>= 3 observations), the "normalised" margin of the
    # earnings-power value (#87); None when the history is too short
    norm_margin: float | None = None


def base_from_fundamentals(f: Fundamentals, price: float | None, splits=(), market_cap: float | None = None) -> BaseInputs:
    """`splits`: [(date, ratio)] from prices. Yahoo prices are split-adjusted, so shares reported before a split must be scaled to match."""
    ttm = f.ttm or (f.annual[-1] if f.annual else None)
    warn = []
    revenue = ttm.income.revenue if ttm else None
    if revenue is None and f.annual and f.annual[-1].income.revenue is not None:
        # quarterly revenue untagged while the 10-K has it (XOM, MPC 2014-2016): value from the latest fiscal year
        revenue = f.annual[-1].income.revenue
        warn.append(f"quarterly revenue not tagged; using FY{f.annual[-1].period.fiscal_year} revenue instead of TTM")
    if ttm is None or revenue is None:
        raise Unsupported(f"{f.ticker}: no TTM/annual revenue in US-GAAP filings (foreign private issuer filing IFRS/20-F?)")
    b = ttm.balance
    leases = b.operating_leases or 0.0
    if b.finance_leases and not any(x.code == "finance_leases_in_debt" for x in f.quality.flags):
        leases += b.finance_leases
    # ADR 007: latest weighted-average diluted shares; cover-page count only as a fallback
    q = next((q for q in reversed(f.quarterly) if q.income.diluted_shares), None)
    sh, basis = (q.income.diluted_shares, q.period.shares_filed or q.period.filed) if q else (None, None)
    if sh is None:
        sh, basis = f.shares_outstanding, f.latest_filing
        warn.append("diluted share count unavailable; using cover-page shares outstanding")
    if not sh:
        raise Unsupported(f"{f.ticker}: no share count in SEC filings")
    ratio = 1.0
    for sd, r in splits:
        if basis and sd > basis:
            ratio *= r
    if ratio != 1.0:
        sh *= ratio
        warn.append(f"share count scaled x{ratio:g} for a stock split after the latest filing")
    if market_cap and price and price > 0 and not 1 / 1.5 < sh / (market_cap / price) < 1.5:
        # SEC counts can cover one share class only (Visa: class A, multi-class XBRL dimensions); Yahoo's market cap covers all
        warn.append(f"SEC share count {sh / 1e6:,.0f}M disagrees with market cap / price ({market_cap / price / 1e6:,.0f}M); using the latter")
        sh = market_cap / price
    if f.antidilutive_excluded and sh and f.antidilutive_excluded / sh >= ANTIDILUTIVE_WARN:
        x = f.antidilutive_excluded * ratio
        warn.append(f"{x / 1e6:,.0f}M potentially dilutive securities ({x / sh:.0%} of the share count) were excluded from "
                    f"diluted EPS as anti-dilutive, usually because of a loss; if they convert or vest, value per share is up to "
                    f"{1 - 1 / (1 + x / sh):.0%} lower")
    for field, v in (("debt", b.total_debt), ("cash", b.cash_and_investments)):
        if v is None:
            warn.append(f"{field} missing; treated as 0")
    growth_vol, margin_vol = history_vol(f)
    fy_bal = f.annual[-1].balance if f.annual else None

    def latest(field: str) -> float:  # quarter balance first; pension items are usually reported only in the 10-K
        v = getattr(b, field)
        if v is None and fy_bal is not None:
            v = getattr(fy_bal, field)
        return v or 0.0
    return BaseInputs(
        growth_vol=growth_vol, margin_vol=margin_vol, norm_margin=normalized_margin(f),
        equity_investments=(latest("equity_investments") + latest("other_investments") * (1 - OTHER_INVESTMENT_TAX)) / 1e6,
        pension_deficit=max(0.0, latest("pension_net_liability")) / 1e6,
        revenue_ttm=revenue / 1e6, fiscal_year_end=(f.annual[-1].period.end.year if f.annual else ttm.period.end.year),
        debt=(b.total_debt or 0.0) / 1e6, leases=leases / 1e6, minorities=(b.nci or 0.0) / 1e6, preferred=latest("preferred") / 1e6,
        cash=(b.cash_and_investments or 0.0) / 1e6, diluted_shares=sh / 1e6, price=price, ticker=f.ticker, warnings=tuple(warn))


ANTIDILUTIVE_WARN = 0.03  # warn when excluded securities are at least 3% of the share count


def history_vol(f: Fundamentals, min_obs: int = 3) -> tuple[float | None, float | None]:
    """(sd of annual revenue growth, sd of annual EBIT margin) over the reported fiscal years; None below `min_obs` points."""
    revs = [p.income.revenue for p in f.annual if p.income.revenue]
    growth = [revs[i] / revs[i - 1] - 1 for i in range(1, len(revs)) if revs[i - 1] > 0]
    margins = [p.income.ebit / p.income.revenue for p in f.annual
               if p.income.ebit is not None and p.income.revenue and p.income.revenue > 0]
    sd = lambda xs: float(np.std(xs)) if len(xs) >= min_obs else None  # noqa: E731
    return sd(growth), sd(margins)


def normalized_margin(f: Fundamentals, years: int = 7, min_obs: int = 3) -> float | None:
    """Median EBIT margin over the last `years` fiscal years: one input to the earnings-power value (Greenwald)."""
    margins = [p.income.ebit / p.income.revenue for p in f.annual[-years:]
               if p.income.ebit is not None and p.income.revenue and p.income.revenue > 0]
    return float(np.median(margins)) if len(margins) >= min_obs else None


def ttm_metrics(f: Fundamentals) -> dict[str, float | None]:
    """TTM denominators in $M, keyed by multiple name (see engine/relative.py). Missing -> None."""
    p = f.ttm or (f.annual[-1] if f.annual else None)
    if p is None:
        return {}
    i, b = p.income, p.balance
    m = lambda v: v / 1e6 if v is not None else None
    ebitda = i.ebit + i.da if i.ebit is not None and i.da is not None else None
    return {"pe": m(i.net_income), "pb": m(b.equity), "ps": m(i.revenue), "ev_sales": m(i.revenue),
            "ev_ebitda": m(ebitda), "ev_ebit": m(i.ebit), "ev_fcf": m(p.fcff)}  # unlevered: EV is a claim on the whole firm
