"""Engine + API schemas. Rates are decimals; money in USD millions; shares in millions."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

MIN_SPREAD = 0.005  # WACC - g floor
ASSUMPTIONS_VERSION = 1  # bump when stored Assumptions JSON needs an upgrade step on read (saved scenarios, snapshots)

LIMITS = {  # field -> (min, max); served to the UI so sliders match the server
    "horizon_years": (5, 10), "revenue_growth_y1": (-0.30, 0.60), "revenue_growth_end": (-0.30, 0.60),
    "ebit_margin_start": (-1.0, 0.80), "ebit_margin_target": (-1.0, 0.80), "margin_converge_years": (1, 10),
    "tax_rate": (0.0, 0.40), "da_pct_rev_start": (0.0, 0.30), "da_pct_rev_end": (0.0, 0.30),
    "capex_pct_rev_start": (0.0, 0.40), "capex_pct_rev_end": (0.0, 0.40), "nwc_pct_delta_rev": (-0.30, 0.60),
    "sbc_pct_rev": (0.0, 0.30), "wacc_override": (0.03, 0.25), "risk_free": (0.0, 0.10), "beta": (0.2, 3.0),
    "equity_risk_premium": (0.02, 0.10), "specific_premium": (0.0, 0.10), "cost_of_debt_pretax": (0.0, 0.20),
    "debt_weight": (0.0, 0.80), "terminal_growth": (-0.02, 0.06), "exit_ebitda_multiple": (2.0, 40.0),
    "growth_path": (-0.50, 1.00),  # per element of the custom per-year revenue growth path
}


def _f(name):
    lo, hi = LIMITS[name]
    return Field(ge=lo, le=hi)


class Assumptions(BaseModel):
    horizon_years: int = Field(default=10, ge=5, le=10)
    revenue_growth_y1: float = _f("revenue_growth_y1")
    revenue_growth_end: float | None = Field(default=None, ge=-0.30, le=0.60)  # None = terminal_growth
    growth_path: list[Annotated[float, _f("growth_path")]] | None = None
    ebit_margin_start: float = _f("ebit_margin_start")
    ebit_margin_target: float = _f("ebit_margin_target")
    margin_converge_years: int = Field(default=5, ge=1, le=10)
    tax_rate: float = _f("tax_rate")
    da_pct_rev_start: float = _f("da_pct_rev_start")
    da_pct_rev_end: float = _f("da_pct_rev_end")
    capex_pct_rev_start: float = _f("capex_pct_rev_start")
    capex_pct_rev_end: float = _f("capex_pct_rev_end")
    nwc_pct_delta_rev: float = _f("nwc_pct_delta_rev")
    sbc_pct_rev: float = _f("sbc_pct_rev")
    sbc_treatment: Literal["expense", "addback"] = "expense"
    wacc_override: float | None = Field(default=None, ge=0.03, le=0.25)
    risk_free: float = _f("risk_free")
    beta: float = _f("beta")
    equity_risk_premium: float = _f("equity_risk_premium")
    specific_premium: float = Field(default=0.0, ge=0.0, le=0.10)
    cost_of_debt_pretax: float = _f("cost_of_debt_pretax")
    debt_weight: float = _f("debt_weight")
    terminal_method: Literal["gordon", "exit_multiple"] = "gordon"
    terminal_growth: float = _f("terminal_growth")
    exit_ebitda_multiple: float = _f("exit_ebitda_multiple")
    mid_year: bool = True
    growth_hold_years: int = Field(default=0, ge=0, le=5)  # years growth stays at year-1 level before fading
    terminal_roic: float | None = Field(default=None, gt=0.0, le=1.0)  # None: legacy (capex >= D&A, NWC); else terminal reinvestment = g / ROIC x NOPAT
    terminal_wacc_delta: float = Field(default=0.0, ge=-0.05, le=0.05)  # terminal-stage WACC minus WACC (beta mean reversion, either direction)

    @property
    def wacc(self) -> float:
        if self.wacc_override is not None:
            return self.wacc_override
        ke = self.risk_free + self.beta * self.equity_risk_premium + self.specific_premium
        return (1 - self.debt_weight) * ke + self.debt_weight * self.cost_of_debt_pretax * (1 - self.tax_rate)

    @model_validator(mode="after")
    def _cross(self):
        if self.growth_path is not None and len(self.growth_path) != self.horizon_years:
            raise ValueError("growth_path length must equal horizon_years")
        if self.margin_converge_years > self.horizon_years:
            raise ValueError("margin_converge_years must be <= horizon_years")
        if self.terminal_method == "gordon":  # for exit_multiple these become warnings in the result
            if self.wacc + self.terminal_wacc_delta - self.terminal_growth < MIN_SPREAD:
                raise ValueError("WACC must exceed terminal growth by at least 0.5 pt")
            if self.terminal_growth > self.risk_free:
                raise ValueError("terminal_growth must not exceed the risk-free rate")
        return self


class ScenarioSet(BaseModel):
    bear: Assumptions
    base: Assumptions
    bull: Assumptions


class ScenarioWeights(BaseModel):
    """Probabilities of the bear / base / bull scenarios (#88). Default 25/50/25; must sum to 1."""
    bear: float = Field(default=0.25, ge=0.0, le=1.0)
    base: float = Field(default=0.50, ge=0.0, le=1.0)
    bull: float = Field(default=0.25, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _sum_to_one(self):
        if abs(self.bear + self.base + self.bull - 1.0) > 1e-6:
            raise ValueError("scenario weights must sum to 1")
        return self


class ScenarioMixture(BaseModel):
    """Monte Carlo over the three scenarios: each draw first picks a scenario by weight, then varies its inputs."""
    scenarios: ScenarioSet
    weights: ScenarioWeights = ScenarioWeights()


class MCMixtureInfo(BaseModel):
    weights: ScenarioWeights
    counts: dict[str, int]  # draws that came from each scenario


class ForecastRow(BaseModel):
    year_index: int
    fiscal_year: int
    revenue: float
    growth: float
    ebit_margin: float
    ebit: float
    taxes: float
    nopat: float
    da: float
    capex: float
    delta_nwc: float
    sbc_addback: float
    fcff: float
    discount_period: float | None  # None on the terminal row: its value is discounted as terminal.pv_tv, not here
    discount_factor: float | None
    pv_fcff: float | None


class TerminalInfo(BaseModel):
    method: str
    tv_gordon: float | None
    tv_exit: float
    tv_used: float
    implied_exit_multiple: float | None
    implied_growth: float | None
    pv_tv: float
    tv_share_of_ev: float | None
    # return on new capital the terminal year implies: g x NOPAT(N+1) / net reinvestment(N+1). None when growth is
    # "free" (net reinvestment <= 0 with g > 0, i.e. unbounded), when NOPAT is not positive, or for exit multiples.
    implied_ronic: float | None = None


class EarningsPower(BaseModel):
    """No-growth anchor (Greenwald EPV, #87): what today's normalised earnings are worth if they never grow."""
    norm_margin: float            # median EBIT margin, last 7 fiscal years
    nopat_norm: float             # $M: TTM revenue x norm_margin (+ lease interest add-back) x (1 - tax)
    epv_firm: float               # $M: nopat_norm / WACC
    epv_per_share: float          # through the same bridge as the DCF
    growth_value_per_share: float  # DCF value per share - EPV per share: what the forecast adds for growth
    price_growth_share: float | None  # share of the price paid for growth: (price - EPV) / price; None without a price


class Bridge(BaseModel):
    debt: float
    leases: float
    minorities: float
    preferred: float
    cash_and_investments: float
    equity_investments: float = 0.0          # added: equity-method stakes at book + non-traded investments after tax
    pension_deficit_after_tax: float = 0.0   # deducted: defined-benefit deficit x (1 - tax rate)
    net_adjustments: float  # equity - EV


class ReverseSolve(BaseModel):
    solved: bool
    implied: float | None = None
    current: float
    reason: str | None = None


class ValuationResult(BaseModel):
    ticker: str
    as_of: date
    currency: Literal["USD"] = "USD"
    wacc: float
    terminal_growth: float
    terminal_method: str
    forecast: list[ForecastRow]
    forecast_terminal: ForecastRow | None = None  # year N+1 normalised (no PV)
    sum_pv_fcff: float
    terminal: TerminalInfo
    enterprise_value: float
    bridge: Bridge
    equity_value: float
    diluted_shares: float
    value_per_share: float
    price: float | None
    upside: float | None
    margin_of_safety: float | None
    reverse: dict[str, ReverseSolve] | None = None  # keys: revenue_growth_y1, ebit_margin_target, wacc, terminal_growth
    # with ?gradient=true (#70): dV/dx per unit of each numeric assumption, and d2V/dx2 for terminal_growth, risk_free and
    # wacc_override; a client estimates V0 + g*dx + 0.5*c*dx^2 while a slider moves. None where not finite.
    gradient: dict[str, float | None] | None = None
    curvature: dict[str, float | None] | None = None
    epv: EarningsPower | None = None  # None without 3 years of margins or when normalised NOPAT is not positive
    warnings: list[str] = []


class AxisSpec(BaseModel):
    param: Literal["wacc", "terminal_growth", "revenue_growth_y1", "ebit_margin_target", "exit_ebitda_multiple",
                   "cost_of_equity", "roe_start", "roe_end", "payout"]  # last four: residual income (phase 5)
    center: float | None = None
    step: float
    n: int = Field(default=7, ge=3, le=15)

    @model_validator(mode="after")
    def _odd(self):
        if self.n % 2 == 0:
            raise ValueError("n must be odd")
        return self


class SensitivityRequest(BaseModel):
    assumptions: Assumptions
    x: AxisSpec | None = None
    y: AxisSpec | None = None


class SensitivityAxis(BaseModel):
    param: str
    values: list[float]


class SensitivityGrid(BaseModel):
    x: SensitivityAxis
    y: SensitivityAxis
    values: list[list[float | None]]  # [y][x] $/share
    upside: list[list[float | None]]
    price: float | None
    base_cell: tuple[int, int]  # [y_idx, x_idx]
    # why a cell has no value (same [y][x] shape; None where values has a number): growth_above_risk_free |
    # spread_too_small (discount rate within the floor of terminal growth) | invalid (any other non-finite result)
    na_reason: list[list[str | None]] | None = None


class ValuationRequest(BaseModel):
    assumptions: Assumptions


# ---------------- Monte Carlo (phase 4) ----------------
MCVarName = Literal["revenue_growth_y1", "ebit_margin_target", "wacc", "terminal_growth", "exit_ebitda_multiple", "capex_pct_rev",
                    "cost_of_equity", "roe_start", "roe_end", "payout"]  # last four: residual income (phase 5)


class MCVariable(BaseModel):
    name: MCVarName
    dist: Literal["normal", "triangular"] = "normal"
    center: float  # normal: mean; triangular: mode
    sd: float | None = Field(default=None, gt=0)  # normal
    low: float | None = None  # triangular
    high: float | None = None
    min: float | None = None  # hard clamp on draws
    max: float | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.dist == "normal" and self.sd is None:
            raise ValueError(f"{self.name}: normal needs sd")
        if self.dist == "triangular" and not (self.low is not None and self.high is not None and self.low <= self.center <= self.high and self.low < self.high):
            raise ValueError(f"{self.name}: triangular needs low <= center <= high and low < high")
        return self


class MCCorrelation(BaseModel):
    a: MCVarName
    b: MCVarName
    rho: float = Field(ge=-0.95, le=0.95)


class MCConfig(BaseModel):
    variables: list[MCVariable]
    correlations: list[MCCorrelation] = []


class MCRequest(BaseModel):
    assumptions: Assumptions
    config: MCConfig | None = None  # None = defaults centred on the assumptions
    n: int = Field(default=10000, ge=500, le=50000)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)  # numpy's default_rng accepts any non-negative int; bounded for the API
    # scenario mixture (#88): when set, draws come from bear / base / bull by weight; `assumptions` stays the base scenario
    # for the tornado and breakevens. DCF companies only.
    mixture: ScenarioMixture | None = None


class MCHistogram(BaseModel):
    edges: list[float]  # len = bins + 1, $/share (trimmed to P1..P99)
    counts: list[int]


class MCTornadoRow(BaseModel):
    variable: str
    low_input: float
    high_input: float
    low_value: float  # $/share with the variable at center - 1 sd (or low), others at center
    high_value: float
    spearman: float  # rank correlation of the variable with value across draws
    variance_share: float  # normalised spearman^2


class MCResult(BaseModel):
    n: int
    seed: int
    price: float | None
    current_value: float  # deterministic value at the assumptions
    mean: float
    std: float
    percentiles: dict[str, float]  # p5 p10 p25 p50 p75 p90 p95
    prob_above_price: float | None
    expected_return: float | None  # mean value / price - 1
    price_percentile: float | None  # share of draws below price
    histogram: MCHistogram
    tornado: list[MCTornadoRow]
    rejection_rate: float
    median_tv_share: float | None
    breakeven: dict[str, ReverseSolve] | None
    config: MCConfig
    mixture: MCMixtureInfo | None = None
    warnings: list[str] = []
