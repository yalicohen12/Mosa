"""Relative valuation: pure functions. $M and M shares (BaseInputs units). See docs/specs/phase-3-relative-valuation.md.

EV = market cap + debt + NCI + preferred - cash&investments. Operating leases are NOT in EV here (ponytail: deviation from
ADR 009's DCF bridge, see ADR 011): US-GAAP EBITDA/EBIT are after operating lease cost, so excluding leases keeps numerator
and denominator consistent, and matches data/multiples.historical_multiples.
"""
import numpy as np

from app.engine.inputs import BaseInputs

MULTIPLES = ["pe", "pb", "ps", "ev_sales", "ev_ebitda", "ev_ebit", "ev_fcf"]
EQUITY = {"pe", "pb", "ps"}
LABELS = {"pe": "P/E", "pb": "P/B", "ps": "P/S", "ev_sales": "EV/Sales", "ev_ebitda": "EV/EBITDA", "ev_ebit": "EV/EBIT", "ev_fcf": "EV/FCF"}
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


def peer_stats(rows: list[dict]) -> dict[str, dict | None]:
    return {k: stats(r["multiples"].get(k) for r in rows) for k in MULTIPLES}


def history_stats(series: list[dict], current: dict) -> dict[str, dict | None]:
    """series: [{date, pe, ...}] (None = n.m.). Adds `current` and its percentile rank (share of history <= current)."""
    out = {}
    for k in MULTIPLES:
        vals = [p.get(k) for p in series if p.get(k) is not None]
        s = stats(vals, MIN_HISTORY)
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


def composite(implied: dict) -> dict | None:
    """Relative value = median of the available core peer-implied low/mid/high (skips n.m. multiples)."""
    use = [k for k in CORE if implied.get(k)]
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
                   blended: dict | None) -> dict:
    bars = []
    if dcf:
        bars.append({"label": "DCF (bear-bull)", "kind": "dcf", **{n: dcf[n] for n in ("low", "mid", "high")}})
    for kind, imp, suffix in (("peer", peer_imp, "peers"), ("history", hist_imp, "own history")):
        bars += [{"label": f"{LABELS[k]} ({suffix})", "kind": kind, **{n: imp[k][n] for n in ("low", "mid", "high")}}
                 for k in MULTIPLES if imp.get(k)]
    if week52:
        bars.append({"label": "52-week range", "kind": "range52w", "low": week52[0], "mid": price, "high": week52[1]})
    if blended:
        bars.append({"label": "Blended value", "kind": "blend", **{n: blended[n] for n in ("low", "mid", "high")}})
    return {"bars": bars, "price": price}
