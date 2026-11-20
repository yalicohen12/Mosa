"""Point-in-time historical multiples (spec 5). One point per quarter, at the date its 4th TTM quarter became known."""
from bisect import bisect_left

from app.data.models import Fundamentals, MultiplePoint, PriceHistory
from app.data.normalize import build_ttm


def _div(a, b):
    return a / b if a is not None and b is not None and b > 0 else None  # non-positive denominator -> n/m


def historical_multiples(f: Fundamentals, px: PriceHistory) -> list[MultiplePoint]:
    """Uses the latest restated values indexed by first_filed (no look-ahead beyond restatements; spec flag pit_uses_restated)."""
    bars = sorted(px.bars, key=lambda b: b.date)
    dates = [b.date for b in bars]
    # Yahoo `Close` (auto_adjust=False) is already split-adjusted. EDGAR share counts are on the basis of the filing that
    # last reported them, so bring each quarter's shares to today's basis using splits after that filing date.
    def after(d):
        r = 1.0
        for sd, ratio in px.splits:
            if sd > d:
                r *= ratio
        return r

    q = []
    for p in f.quarterly:
        p = p.model_copy(deep=True)
        if p.income.diluted_shares:
            p.income.diluted_shares *= after(p.period.shares_filed or p.period.filed)
        q.append(p)
    out = []
    for i in range(3, len(q)):
        ttm = build_ttm(q[i - 3:i + 1])
        d = q[i].period.first_filed
        if ttm is None or d is None:
            continue
        j = bisect_left(dates, d)
        if j >= len(bars):
            continue
        bar = bars[j]
        price = bar.close
        inc, bs, cf = ttm.income, ttm.balance, ttm.cashflow
        mcap = price * inc.diluted_shares if inc.diluted_shares else None
        ev = None
        if mcap is not None and bs.total_debt is not None and bs.cash_and_investments is not None:
            ev = mcap + bs.total_debt + (bs.nci or 0) - bs.cash_and_investments
        ebitda = inc.ebit + inc.da if inc.ebit is not None and inc.da is not None else None
        out.append(MultiplePoint(date=bar.date, price=price, market_cap=mcap, ev=ev, pe=_div(mcap, inc.net_income),
                                 pb=_div(mcap, bs.equity), ps=_div(mcap, inc.revenue), ev_sales=_div(ev, inc.revenue),
                                 ev_ebitda=_div(ev, ebitda), ev_ebit=_div(ev, inc.ebit), ev_fcff=_div(ev, cf.fcf)))
    return out
