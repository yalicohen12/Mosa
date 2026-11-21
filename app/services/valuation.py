"""Valuation service (ADR 019): runs the engine for one company with the caller's assumptions, picking the DCF or
residual-income model from the company context. No HTTP, no data access beyond the context service."""
import numpy as np

from app.core.errors import InvalidInput
from app.engine import montecarlo, ri_montecarlo
from app.engine import residual_income as ri_eng
from app.engine.dcf import value
from app.engine.schemas import Assumptions, AxisSpec, MCConfig, MCResult, SensitivityGrid, ValuationResult
from app.engine.sensitivity import sensitivity
from app.services.company_context import CompanyContextService, ri_assumptions

AnyAssumptions = Assumptions | ri_eng.RIAssumptions


class ValuationService:
    def __init__(self, companies: CompanyContextService):
        self.companies = companies

    def value(self, ticker: str, a: AnyAssumptions, reverse: bool = True) -> ValuationResult | ri_eng.RIResult:
        c = self.companies.ready(ticker)
        if c.is_ri:
            return ri_eng.ri_value(c.base, ri_assumptions(a), reverse=reverse)
        return value(c.base, a, reverse=reverse)

    def sensitivity(self, ticker: str, a: AnyAssumptions, x: AxisSpec | None, y: AxisSpec | None) -> SensitivityGrid:
        c = self.companies.ready(ticker)
        if c.is_ri:
            return ri_eng.ri_sensitivity(c.base, ri_assumptions(a), x, y)
        return sensitivity(c.base, a, x, y)

    def mc_defaults(self, ticker: str, a: AnyAssumptions) -> MCConfig:
        """Default distributions + correlations centred on the given assumptions (to populate the editor)."""
        c = self.companies.ready(ticker)
        if c.is_ri:
            return ri_montecarlo.default_config(ri_assumptions(a))
        return montecarlo.default_config(a, c.base)

    def monte_carlo(self, ticker: str, a: AnyAssumptions, config: MCConfig | None, n: int, seed: int) -> MCResult:
        c = self.companies.ready(ticker)
        if c.is_ri:
            a = ri_assumptions(a)
        try:
            return montecarlo.run(c.base, a, config, n, seed)
        except np.linalg.LinAlgError as e:
            raise InvalidInput("correlation matrix is not positive definite: reduce the correlations") from e
