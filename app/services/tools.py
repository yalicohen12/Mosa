"""Tool service (ADR 025): compact, read-only views of a valuation for the MCP server and the `mosa` CLI.

Both front ends call this one service, which calls the same services the HTTP controllers use, so a number from a tool
is the number the web app shows. Outputs are small JSON-able dicts (money in $ per share or $M as labelled, rates as
decimals), always with `as_of` and `data_version` so an agent can say what the answer is based on."""
from typing import Literal

from app.core.errors import InvalidInput
from app.engine import residual_income as ri_eng
from app.engine import stress as stress_eng
from app.engine.schemas import Assumptions, AxisSpec, MCResult, ValuationResult
from app.services.baserates import BaseRateService
from app.services.company_context import CompanyContextService, Ctx
from app.services.relative import RelativeService
from app.services.tickers import TickerService
from app.services.valuation import AnyAssumptions, ValuationService

Scenario = Literal["bear", "base", "bull"]
Json = dict[str, object]
DISCLAIMER = "Model output for research, not investment advice."
MC_MAX_DRAWS = 20000  # tools are interactive: keep a run well under a second


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else round(float(x), nd)


class ToolService:
    def __init__(self, companies: CompanyContextService, valuation: ValuationService, tickers: TickerService,
                 relative: RelativeService, baserates: BaseRateService):
        # private: the public names are the tools themselves (value, relative, baserates, ...)
        self._companies, self._valuation, self._tickers = companies, valuation, tickers
        self._relative, self._rates = relative, baserates

    # ---- helpers
    def _ctx(self, ticker: str) -> Ctx:
        return self._companies.ready(ticker)

    def assumptions(self, ticker: str, scenario: Scenario = "base", overrides: dict[str, float] | None = None) -> AnyAssumptions:
        """The default scenario's assumptions, with optional field overrides validated by the engine schema."""
        c = self._ctx(ticker)
        if scenario not in ("bear", "base", "bull"):
            raise InvalidInput(f"scenario must be bear, base or bull, not {scenario!r}")
        raw = dict(c.payload["default_assumptions"][scenario])
        model = ri_eng.RIAssumptions if c.is_ri else Assumptions
        for k, v in (overrides or {}).items():
            if k not in model.model_fields:
                raise InvalidInput(f"unknown assumption {k!r}; one of {sorted(model.model_fields)}")
            raw[k] = v
        return model.model_validate(raw)

    def _head(self, c: Ctx) -> Json:
        p = c.payload
        return {"ticker": p["ticker"], "name": p.get("name"), "model": p.get("model", "fcff"), "price": _r(p.get("price"), 2),
                "as_of": p.get("as_of"), "data_version": p.get("data_version")}

    # ---- tools
    def search(self, query: str, limit: int = 10) -> list[dict[str, str]]:
        return self._tickers.search(query, max(1, min(limit, 25)))

    def company(self, ticker: str) -> Json:
        c = self._companies.get(ticker)
        p = c.payload
        if p.get("status") != "ready":
            return {"ticker": ticker.upper(), "status": p.get("status"), "reason": p.get("reason")}
        base = p["default_assumptions"]["base"]
        keys = ("revenue_growth_y1", "ebit_margin_target", "wacc_override", "terminal_growth", "roe_end", "cost_of_equity")
        dq = p.get("data_quality") or []
        return {**self._head(c), "status": "ready", "sector": p.get("sector"), "industry": p.get("industry"),
                "scenario_values": {k: _r(v, 2) for k, v in p["scenario_values"].items()},
                "default_base_assumptions": {k: _r(base[k]) for k in keys if base.get(k) is not None},
                "data_warnings": [f"{d.get('field')}: {d.get('msg')}" for d in dq if d.get("severity") in ("warn", "critical")][:8],
                "note": DISCLAIMER}

    def value(self, ticker: str, scenario: Scenario = "base", overrides: dict[str, float] | None = None) -> Json:
        a = self.assumptions(ticker, scenario, overrides)
        res = self._valuation.value(ticker, a, reverse=True)
        out: Json = {**self._head(self._ctx(ticker)), "scenario": scenario, "overrides": overrides or {},
                     "value_per_share": _r(res.value_per_share, 2), "upside": _r(res.upside),
                     "margin_of_safety": _r(res.margin_of_safety), "warnings": res.warnings[:6], "note": DISCLAIMER}
        if isinstance(res, ValuationResult):
            out.update(wacc=_r(res.wacc), terminal_growth=_r(res.terminal_growth), terminal_method=res.terminal_method,
                       terminal_share_of_ev=_r(res.terminal.tv_share_of_ev),
                       enterprise_value_musd=_r(res.enterprise_value, 0), equity_value_musd=_r(res.equity_value, 0),
                       diluted_shares_m=_r(res.diluted_shares, 1))
        else:
            out.update(book_value_per_share=_r(res.bv0, 2), terminal_share=_r(res.tv_share))
        return out

    def full_value(self, ticker: str, scenario: Scenario = "base", overrides: dict[str, float] | None = None
                   ) -> tuple[AnyAssumptions, ValuationResult | ri_eng.RIResult]:
        """The complete engine result (same shape as POST /companies/{t}/valuation) and the assumptions used."""
        a = self.assumptions(ticker, scenario, overrides)
        return a, self._valuation.value(ticker, a, reverse=True)

    def reverse(self, ticker: str, scenario: Scenario = "base", overrides: dict[str, float] | None = None) -> Json:
        """What the current price implies, one variable at a time, against the assumptions used."""
        a = self.assumptions(ticker, scenario, overrides)
        res = self._valuation.value(ticker, a, reverse=True)
        implied = {k: {"implied": _r(s.implied), "yours": _r(s.current), "solved": s.solved, "reason": s.reason}
                   for k, s in (res.reverse or {}).items()}
        return {**self._head(self._ctx(ticker)), "scenario": scenario, "value_per_share": _r(res.value_per_share, 2),
                "market_implied": implied, "note": DISCLAIMER}

    def sensitivity(self, ticker: str, x: str = "wacc", y: str = "terminal_growth", step_x: float = 0.005,
                    step_y: float = 0.0025, n: int = 5, scenario: Scenario = "base") -> Json:
        a = self.assumptions(ticker, scenario)
        grid = self._valuation.sensitivity(ticker, a, AxisSpec(param=x, step=step_x, n=n), AxisSpec(param=y, step=step_y, n=n))
        return {**self._head(self._ctx(ticker)), "scenario": scenario,
                "x": {"param": grid.x.param, "values": [_r(v) for v in grid.x.values]},
                "y": {"param": grid.y.param, "values": [_r(v) for v in grid.y.values]},
                "values_per_share": [[_r(v, 2) for v in row] for row in grid.values], "rows_are": "y", "note": DISCLAIMER}

    def montecarlo(self, ticker: str, n: int = 5000, seed: int = 42, scenario: Scenario = "base",
                   overrides: dict[str, float] | None = None) -> Json:
        if not 500 <= n <= MC_MAX_DRAWS:
            raise InvalidInput(f"n must be between 500 and {MC_MAX_DRAWS}")
        a = self.assumptions(ticker, scenario, overrides)
        r: MCResult = self._valuation.monte_carlo(ticker, a, None, n, seed)
        top = sorted(r.tornado, key=lambda t: -t.variance_share)[:5]
        return {**self._head(self._ctx(ticker)), "scenario": scenario, "draws": r.n, "seed": r.seed,
                "value_at_assumptions": _r(r.current_value, 2), "percentiles": {k: _r(v, 2) for k, v in r.percentiles.items()},
                "prob_value_above_price": _r(r.prob_above_price), "price_percentile": _r(r.price_percentile),
                "drivers": [{"variable": t.variable, "variance_share": _r(t.variance_share, 3),
                             "low_value": _r(t.low_value, 2), "high_value": _r(t.high_value, 2)} for t in top],
                "warnings": r.warnings[:6],
                "note": "Probabilities are calibrated against a point-in-time backtest but the base value has shown no "
                        "ranking skill; read them as uncertainty, not odds. " + DISCLAIMER}

    def relative(self, ticker: str, dcf_weight: float = 0.5) -> Json:
        if not 0 <= dcf_weight <= 1:
            raise InvalidInput("dcf_weight must be between 0 and 1")
        p = self._relative.view(ticker, dcf_weight)
        if p.get("status") != "ready":
            return {"ticker": ticker.upper(), "status": p.get("status"), "reason": p.get("reason")}
        bars = [{"label": b.get("label"), **{k: _r(b.get(k), 2) for k in ("low", "mid", "high")}}
                for b in p.get("football_field", {}).get("bars", [])]
        bl = p.get("blended", {})
        return {"ticker": ticker.upper(), "price": _r(p.get("football_field", {}).get("price"), 2),
                "blended": {k: _r(bl.get(k), 2) for k in ("low", "mid", "high")}, "dcf_weight": dcf_weight,
                "football_field": bars, "note": DISCLAIMER}

    def baserates(self, ticker: str) -> Json:
        c = self._ctx(ticker)
        if c.is_ri:
            return {"ticker": ticker.upper(), "available": False, "reason": "not_applicable_financials"}
        r = self._rates.for_company(getattr(c.base, "revenue_ttm", 0.0) * 1e6, c.payload.get("sic"))
        if not r.available:
            return {"ticker": ticker.upper(), "available": False, "reason": r.reason}
        return {"ticker": ticker.upper(), "available": True, "as_of": r.as_of,
                "metrics": {m: {"group": x.group.label, "n": x.summary.n,
                                "percentiles": {k: _r(v) for k, v in (x.summary.percentiles or {}).items()}}
                            for m, x in r.rates.items()},
                "note": "Outside view from SEC XBRL frames (survivors and acquisitions included), not a forecast."}

    def stress(self, ticker: str, templates: list[stress_eng.StressId] | None = None, scenario: Scenario = "base",
               overrides: dict[str, float] | None = None) -> Json:
        """Value under the macro stress templates (2008 crisis, 2022 rates, 2020 pandemic); DCF companies only."""
        bad = [t for t in templates or [] if t not in stress_eng.TEMPLATES]  # the CLI passes plain strings
        if bad:
            raise InvalidInput(f"unknown stress template {bad[0]!r}; one of {list(stress_eng.TEMPLATES)}")
        a = self.assumptions(ticker, scenario, overrides)
        r = self._valuation.stress(ticker, a, templates or None)
        return {**self._head(self._ctx(ticker)), "scenario": scenario, "value_unstressed": _r(r.base_value, 2),
                "prob_value_above_price_unstressed": _r(r.base_prob_above_price), "draws_per_scenario": r.n,
                "scenarios": [{"template": x.plan.template, "label": x.plan.label, "basis": x.plan.basis,
                               "value": _r(x.value, 2), "value_change": _r(x.value_change_pct),
                               "prob_value_above_price": _r(x.prob_above_price),
                               "p10_p50_p90": [_r(x.p10, 2), _r(x.p50, 2), _r(x.p90, 2)],
                               "revenue_shock": _r(x.plan.revenue_change), "margin_shock_pt": _r(None if x.plan.margin_change is None else x.plan.margin_change * 100, 2),
                               "notes": x.plan.notes, "sources": x.plan.sources} for x in r.results],
                "note": "Each scenario replays a historical episode's market shocks and, where Mosa has the filings, the company's "
                        "own operating hit; a scenario, not a forecast. " + DISCLAIMER}

    def refresh(self, ticker: str) -> Json:
        """Re-check SEC and prices for one company (the only tool that fetches; still read-only for user data)."""
        c = self._companies.refresh(ticker)
        self._relative.invalidate(ticker.upper())
        return {**self._head(c), "status": c.payload.get("status")}
