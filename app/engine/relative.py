"""Relative valuation: pure functions. $M and M shares (BaseInputs units). See docs/specs/phase-3-relative-valuation.md.

EV = market cap + debt + NCI + preferred - cash&investments. Operating leases are NOT in EV here (ponytail: deviation from
ADR 009's DCF bridge, see ADR 011): US-GAAP EBITDA/EBIT are after operating lease cost, so excluding leases keeps numerator
and denominator consistent, and matches data/multiples.historical_multiples.
"""
import numpy as np

from app.engine.inputs import BaseInputs

MULTIPLES = ["pe", "pb", "ps", "ev_sales", "ev_ebitda", "ev_ebit", "ev_fcf"]
EQUITY = {"pe", "pb", "ps"}
FIN_MULTIPLES = ["pe", "pb", "ptbv"]  # financials: per-share metrics (EPS, book, tangible book); no EV/sales multiples
FIN_CORE = ["pe", "ptbv"]  # P/B is shown but excluded from the blend: it ignores intangibles, P/TBV is the cleaner book anchor
LABELS = {"ptbv": "P/TBV", "pe": "P/E", "pb": "P/B", "ps": "P/S", "ev_sales": "EV/Sales", "ev_ebitda": "EV/EBITDA", "ev_ebit": "EV/EBIT", "ev_fcf": "EV/FCF"}
CORE = ["pe", "ev_ebitda", "ev_ebit", "ev_fcf"]  # profit-based multiples drive the blend; P/B, P/S, EV/Sales ignore margins
MIN_PEERS = 3
MIN_HISTORY = 8


def _bridge(base: BaseInputs) -> float:
    return base.debt + base.minorities + base.preferred - base.cash


def current_multiples(metrics: dict, base: BaseInputs, price: float) -> dict[str, float | None]:
    mcap = price * base.diluted_shares
    ev = mcap + _bridge(base)
    out = {}
    for k in MULTIPLES:
        d = metrics.get(k)
        out[k] = ((mcap if k in EQUITY else ev) / d) if d is not None and d > 0 else None  # non-positive denominator -> n.m.
    return out


def stats(values, min_n: int = MIN_PEERS) -> dict | None:
    v = np.array([x for x in values if x is not None], dtype=float)
    if len(v) < min_n:
        return None
    return {"n": int(len(v)), "median": float(np.median(v)), "p25": float(np.percentile(v, 25)), "p75": float(np.percentile(v, 75)),
            "min": float(v.min()), "max": float(v.max())}


def peer_stats(rows: list[dict], keys=MULTIPLES) -> dict[str, dict | None]:
    return {k: stats(r["multiples"].get(k) for r in rows) for k in keys}


def history_stats(series: list[dict], current: dict, keys=MULTIPLES, min_n: int = MIN_HISTORY) -> dict[str, dict | None]:
    """series: [{date, pe, ...}] (None = n.m.). Adds `current` and its percentile rank (share of history <= current)."""
    out = {}
    for k in keys:
        vals = [p.get(k) for p in series if p.get(k) is not None]
        s = stats(vals, min_n)
        if s and current.get(k) is not None:
            s["current"] = current[k]
            s["percentile"] = float(np.mean(np.array(vals) <= current[k]))
        out[k] = s
    return out


def implied_price(k: str, multiple: float | None, metric: float | None, base: BaseInputs) -> float | None:
    if multiple is None or metric is None or metric <= 0:
        return None
    v = multiple * metric if k in EQUITY else multiple * metric - _bridge(base)
    p = v / base.diluted_shares
    return p if p > 0 else None  # negative equity value -> n.m.


def implied_range(st: dict | None, k: str, metric, base: BaseInputs) -> dict | None:
    if not st:
        return None
    r = {n: implied_price(k, st[s], metric, base) for n, s in (("low", "p25"), ("mid", "median"), ("high", "p75"))}
    return r if all(x is not None for x in r.values()) else None


def implied_all(st: dict, metrics: dict, base: BaseInputs) -> dict[str, dict | None]:
    return {k: implied_range(st.get(k), k, metrics.get(k), base) for k in MULTIPLES}


def composite(implied: dict, core=CORE) -> dict | None:
    """Relative value = median of the available core peer-implied low/mid/high (skips n.m. multiples)."""
    use = [k for k in core if implied.get(k)]
    if not use:
        return None
    return {**{n: float(np.median([implied[k][n] for k in use])) for n in ("low", "mid", "high")}, "basis": use}


def blend(dcf: dict | None, rel: dict | None, dcf_weight: float = 0.5) -> dict | None:
    """dcf/rel: {low, mid, high}. A missing component gets weight 0 and the other 1."""
    if dcf is None and rel is None:
        return None
    w = 1.0 if rel is None else 0.0 if dcf is None else dcf_weight
    out = {n: (dcf[n] if dcf else 0) * w + (rel[n] if rel else 0) * (1 - w) for n in ("low", "mid", "high")}
    return {**out, "dcf_weight": w}


def football_field(dcf: dict | None, peer_imp: dict, hist_imp: dict, week52: tuple[float, float] | None, price: float,
                   blended: dict | None, keys=MULTIPLES, dcf_label: str = "DCF (bear-bull)") -> dict:
    bars = []
    if dcf:
        bars.append({"label": dcf_label, "kind": "dcf", **{n: dcf[n] for n in ("low", "mid", "high")}})
    for kind, imp, suffix in (("peer", peer_imp, "peers"), ("history", hist_imp, "own history")):
        bars += [{"label": f"{LABELS[k]} ({suffix})", "kind": kind, **{n: imp[k][n] for n in ("low", "mid", "high")}}
                 for k in keys if imp.get(k)]
    if week52:
        bars.append({"label": "52-week range", "kind": "range52w", "low": week52[0], "mid": price, "high": week52[1]})
    if blended:
        bars.append({"label": "Mix with multiples", "kind": "blend", **{n: blended[n] for n in ("low", "mid", "high")}})
    return {"bars": bars, "price": price}


# ---- financials (residual-income companies): per-share metrics, no EV bridge ----
def fin_metrics(fin, base) -> dict[str, float | None]:
    """EPS, book and tangible book per share on the RIBase share count (so P/E = mcap / net income to common)."""
    from app.engine.ri_defaults import _latest
    p = _latest(fin)
    ni = p.net_income_common if p else None
    return {"pe": ni / 1e6 / base.diluted_shares if ni is not None else None, "pb": base.total_bv_ps, "ptbv": base.tangible_bv_ps}


def fin_multiples(metrics: dict, price: float) -> dict[str, float | None]:
    return {k: price / m if m is not None and m > 0 else None for k, m in metrics.items()}  # non-positive denominator -> n.m.


def fin_implied(st: dict, metrics: dict) -> dict[str, dict | None]:
    out = {}
    for k in FIN_MULTIPLES:
        s, m = st.get(k), metrics.get(k)
        r = {n: s[q] * m for n, q in (("low", "p25"), ("mid", "median"), ("high", "p75"))} if s and m is not None and m > 0 else None
        out[k] = r if r and all(x > 0 for x in r.values()) else None
    return out


def fin_history(fin, px, fye_month: int | None, lag_days: int = 60) -> list[dict]:
    """Point-in-time P/E, P/B, P/TBV per fiscal year: price on the first bar >= FY end + lag (10-K filing), that FY's per-share figures.
    ponytail: annual only (FinPeriod has no filing date); shares are split-adjusted to today's basis with px.splits."""
    from bisect import bisect_left
    from datetime import date, timedelta
    bars = sorted(px.bars, key=lambda b: b.date)
    dates = [b.date for b in bars]
    m = fye_month or 12
    out = []
    for p in fin.annual:
        if p.fiscal_year is None or not p.diluted_shares:
            continue
        end = date(p.fiscal_year + (m == 12) , m % 12 + 1, 1) - timedelta(days=1)  # last day of FY month
        d = end + timedelta(days=lag_days)
        j = bisect_left(dates, d)
        if j >= len(bars):
            continue
        sh = p.diluted_shares
        for sd, ratio in px.splits:
            if sd > d:
                sh *= ratio
        price = bars[j].close
        per = lambda v: v / sh if v is not None else None  # noqa: E731, B023  (called within this iteration)
        out.append({"date": bars[j].date.isoformat(), **fin_multiples({"pe": per(p.net_income_common), "pb": per(p.equity_common), "ptbv": per(p.tangible_equity)}, price)})
    return out
