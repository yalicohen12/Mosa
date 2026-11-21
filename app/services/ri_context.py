"""Residual-income (financials) payload for the company context. Engine does the math; this only shapes JSON."""
from app.engine import ri_defaults as rd
from app.engine.defaults import MacroInputs
from app.engine.residual_income import RI_LIMITS, RIBase

BLEND = {"bear": 0.25, "base": 0.50, "bull": 0.25}


def history(fin, tangible: bool) -> list[dict]:
    rows, prev = [], None
    for p in list(fin.annual[-6:]) + ([fin.ttm] if fin.ttm else []):
        sh = p.diluted_shares
        eq, te = p.equity_common, p.tangible_equity
        ni = p.net_income_common
        avg = lambda cur, pr: (cur + pr) / 2 if cur is not None and pr is not None else cur  # noqa: E731
        paid = (p.dividends_common or 0) + (p.buybacks or 0) if (p.dividends_common is not None or p.buybacks is not None) else None
        rows.append({"label": p.label, "book_value_ps": eq / sh if eq is not None and sh else None,
                     "tangible_bv_ps": te / sh if te is not None and sh else None, "eps": ni / sh if ni is not None and sh else None,
                     "roe": ni / avg(eq, prev.equity_common if prev else None) if ni is not None and eq else None,
                     "rotce": ni / avg(te, prev.tangible_equity if prev else None) if ni is not None and te else None,
                     "payout": paid / ni if paid is not None and ni and ni > 0 else None})
        if p.label != "TTM":
            prev = p
    return rows


def build(f, px, macro: MacroInputs, meta: dict, dq: list[dict], weekly: list) -> tuple[RIBase, dict]:
    fin = f.financials
    if fin is None:
        raise ValueError("no financials block for a residual-income company")
    base = rd.ri_base_from_financials(fin, px.last_price, px.splits, f.shares_outstanding)
    a, prov, ddq, anchors = rd.derive_ri_assumptions(fin, macro, px.last_price, base.diluted_shares)
    sc = rd.ri_scenarios(a, anchors)
    from app.engine.residual_income import ri_value
    sv = {k: ri_value(base, sc[k], reverse=False).value_per_share for k in BLEND}
    sv["blended"] = sum(sv[k] * w for k, w in BLEND.items())
    payload = {"status": "ready", "model": "ri", **meta, "price_history": weekly, "history": history(fin, a.use_tangible),
               "data_quality": dq + ddq + [{"field": "book_value", "severity": "warn", "msg": w} for w in base.warnings],
               "default_assumptions": {k: v.model_dump() for k, v in sc.items()}, "default_provenance": prov, "scenario_values": sv,
               "limits": {k: list(v) for k, v in RI_LIMITS.items()}}
    return base, payload
