"""Valuation service (ADR 019): runs the engine for one company with the caller's assumptions, picking the DCF or
residual-income model from the company context. No HTTP, no data access beyond the context service."""
import numpy as np

from app.core.errors import InvalidInput
from app.core.observability import timed
from app.engine import montecarlo, ri_montecarlo
from app.engine import residual_income as ri_eng
from app.engine import stress as stress_eng
from app.engine.dcf import value
from app.engine.patch import AssumptionPatch, PatchError, PatchResult, apply_patch, changes
from app.engine.schemas import Assumptions, AxisSpec, MCConfig, MCResult, ScenarioMixture, SensitivityGrid, ValuationResult
from app.engine.sensitivity import sensitivity
from app.services.company_context import CompanyContextService, ri_assumptions

AnyAssumptions = Assumptions | ri_eng.RIAssumptions
STRESS_DRAWS = 4000  # per scenario: P(value > price) to about +/-1.5 pt, all three templates well under a second


class ValuationService:
    def __init__(self, companies: CompanyContextService):
        self.companies = companies

    def value(self, ticker: str, a: AnyAssumptions, reverse: bool = True, gradient: bool = False) -> ValuationResult | ri_eng.RIResult:
        c = self.companies.ready(ticker)
        with timed("engine"):
            if c.is_ri:  # the gradient is DCF-only (#70); residual-income results never carry one
                return ri_eng.ri_value(c.base, ri_assumptions(a), reverse=reverse)
            return value(c.base, a, reverse=reverse, gradient=gradient)

    def sensitivity(self, ticker: str, a: AnyAssumptions, x: AxisSpec | None, y: AxisSpec | None) -> SensitivityGrid:
        c = self.companies.ready(ticker)
        with timed("engine"):
            if c.is_ri:
                return ri_eng.ri_sensitivity(c.base, ri_assumptions(a), x, y)
            return sensitivity(c.base, a, x, y)

    def mc_defaults(self, ticker: str, a: AnyAssumptions) -> MCConfig:
        """Default distributions + correlations centred on the given assumptions (to populate the editor)."""
        c = self.companies.ready(ticker)
        if c.is_ri:
            return ri_montecarlo.default_config(ri_assumptions(a))
        return montecarlo.default_config(a, c.base)

    def monte_carlo(self, ticker: str, a: AnyAssumptions, config: MCConfig | None, n: int, seed: int,
                    mixture: ScenarioMixture | None = None) -> MCResult:
        c = self.companies.ready(ticker)
        if c.is_ri:
            if mixture is not None:
                raise InvalidInput("scenario mixtures apply to DCF (FCFF) companies only", code="mixture_unsupported")
            a = ri_assumptions(a)
        try:
            with timed("engine"):
                if mixture is not None:
                    return montecarlo.run_mixture(c.base, mixture, config, n, seed)
                return montecarlo.run(c.base, a, config, n, seed)
        except np.linalg.LinAlgError as e:
            raise InvalidInput("correlation matrix is not positive definite: reduce the correlations") from e

    def patch(self, ticker: str, a: AnyAssumptions, p: AssumptionPatch, reverse: bool = False) -> PatchResult:
        """Apply an AssumptionPatch and value the result next to the unpatched assumptions (DCF companies only)."""
        c = self.companies.ready(ticker)
        if c.is_ri or not isinstance(a, Assumptions):
            raise InvalidInput("assumption patches apply to DCF (FCFF) assumptions only", code="patch_unsupported")
        try:
            pa, warnings = apply_patch(a, p)
        except PatchError as e:
            raise InvalidInput(str(e), code="invalid_patch") from e
        before = value(c.base, a, reverse=False).value_per_share
        res = value(c.base, pa, reverse=reverse)
        after = res.value_per_share
        delta = None if before is None or after is None else after - before
        pct = None if delta is None or not before else delta / abs(before)
        return PatchResult(label=p.label, source=p.source, assumptions=pa, warnings=warnings, changes=changes(a, pa),
                           value_before=before, value_after=after, delta=delta, delta_pct=pct, result=res)

    def stress(self, ticker: str, a: AnyAssumptions, templates: list[stress_eng.StressId] | None = None,
               n: int = STRESS_DRAWS, seed: int = 42) -> stress_eng.StressReport:
        """Value the company under each macro stress template (#108). Every stressed case is an AssumptionPatch run through
        the same value() and montecarlo.run() as any other edit; history for the company's own shocks is its long_history."""
        c = self.companies.ready(ticker)
        if c.is_ri or not isinstance(a, Assumptions):
            raise InvalidInput("stress templates apply to DCF (FCFF) assumptions only", code="stress_unsupported")
        f = self.companies.market.fundamentals(ticker)
        history = {h.fiscal_year: (h.revenue, h.ebit) for h in f.long_history}
        base_mc = montecarlo.run(c.base, a, None, n, seed, breakeven=False)
        out = []
        for tid in templates or list(stress_eng.TEMPLATES):
            plan = stress_eng.build(tid, a, history)
            try:
                sa, warnings = apply_patch(a, plan.patch)
            except PatchError as e:
                raise InvalidInput(f"{plan.label}: {e}", code="invalid_patch") from e
            mc = montecarlo.run(c.base, sa, None, n, seed, breakeven=False)
            v = mc.current_value
            chg = None if not base_mc.current_value else v / base_mc.current_value - 1
            out.append(stress_eng.StressResult(plan=plan, warnings=warnings, assumptions=sa, value=v, value_change_pct=chg,
                                               prob_above_price=mc.prob_above_price, p10=mc.percentiles["p10"],
                                               p50=mc.percentiles["p50"], p90=mc.percentiles["p90"]))
        return stress_eng.StressReport(ticker=ticker.upper(), price=c.base.price, base_value=base_mc.current_value,
                                       base_prob_above_price=base_mc.prob_above_price, n=n, results=out)
