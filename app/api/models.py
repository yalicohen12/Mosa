"""Response models for the company, relative, peers, search and status endpoints (ADR 020).

Pydantic is the source of truth for the API contract: these models feed the OpenAPI schema that the web client's
types and runtime validators are generated from. `extra="forbid"` makes a service payload that grows a field the
contract doesn't declare fail the contract tests instead of being dropped silently on the way out."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.engine.residual_income import RIAssumptions
from app.engine.schemas import ScenarioSet

Severity = Literal["info", "warn", "critical"]
MultipleKey = Literal["pe", "pb", "ptbv", "ps", "ev_sales", "ev_ebitda", "ev_ebit", "ev_fcf"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- /companies/{ticker}

class DataQualityNote(Strict):
    field: str
    severity: Severity
    msg: str


class Reliability(Strict):
    level: Literal["ok", "low", "unusable"]
    reasons: list[str]


class ScenarioValues(Strict):
    """$/share for each default scenario and the 25/50/25 weighted value (reliability flags a non-finite one as unusable)."""
    bear: float
    base: float
    bull: float
    blended: float


class HistoryRow(Strict):
    """One fiscal year (or TTM): revenue and FCF in $M, the rest as decimals of revenue."""
    label: str
    revenue: float | None
    ebit_margin: float | None
    fcf: float | None
    capex_pct: float | None
    da_pct: float | None


class RIHistoryRow(Strict):
    label: str
    book_value_ps: float | None
    tangible_bv_ps: float | None
    eps: float | None
    roe: float | None
    rotce: float | None
    payout: float | None


class RIScenarioSet(Strict):
    bear: RIAssumptions
    base: RIAssumptions
    bull: RIAssumptions


class LatestFiling(Strict):
    """Newest filed period the numbers include (10-K for a fiscal year, 10-Q for a quarter)."""
    form: Literal["10-K", "10-Q"]
    filed: str
    period_end: str
    fiscal_year: int
    fiscal_quarter: int | None


class DataVersion(Strict):
    """What a company's numbers are built from; POST /companies/{t}/refresh returns a new one."""
    normalizer: int
    latest_filing: LatestFiling | None
    accession: str | None = None  # EDGAR accession of the newest filing in the numbers
    fundamentals_as_of: str  # when SEC was last checked
    prices_as_of: str
    rf_as_of: str | None = None  # date of the risk-free observation (FRED DGS10)
    key: str = ""  # n{normalizer}:{accession}:{price date}:{risk-free date}; stored with snapshots


class CompanyMeta(Strict):
    ticker: str
    name: str
    sector: str | None
    industry: str | None
    sector_model: str
    as_of: str
    price: float
    sic: int | None
    latest_filing: str | None
    data_version: DataVersion


class CompanyReady(CompanyMeta):
    """A company valued with the FCFF DCF."""
    status: Literal["ready"]
    model: Literal["fcff"]
    price_history: list[tuple[str, float]]  # weekly [date, close]
    history: list[HistoryRow]
    data_quality: list[DataQualityNote]
    default_assumptions: ScenarioSet
    default_provenance: dict[str, str]
    scenario_values: ScenarioValues
    limits: dict[str, tuple[float, float]]
    min_wacc_spread: float
    reliability: Reliability


class CompanyRI(CompanyMeta):
    """A bank, broker or other financial valued with residual income (model "ri")."""
    status: Literal["ready"]
    model: Literal["ri"]
    price_history: list[tuple[str, float]]
    history: list[RIHistoryRow]
    data_quality: list[DataQualityNote]
    default_assumptions: RIScenarioSet
    default_provenance: dict[str, str]
    scenario_values: ScenarioValues
    limits: dict[str, tuple[float, float]]
    reliability: Reliability


class CompanyUnsupported(Strict):
    """A known company Mosa can't value (REIT, insurer, foreign filer, too little US-GAAP data). Meta is set when known."""
    status: Literal["unsupported"]
    reason: str
    ticker: str
    name: str | None = None
    sector: str | None = None
    industry: str | None = None
    sector_model: str | None = None
    as_of: str | None = None
    price: float | None = None
    sic: int | None = None
    latest_filing: str | None = None


CompanyView = CompanyReady | CompanyRI | CompanyUnsupported


# ---- /companies/{ticker}/relative

class Range(Strict):
    low: float
    mid: float
    high: float


class RangeWithBasis(Range):
    basis: list[MultipleKey]  # the core multiples the median was taken over


class MultipleStats(Strict):
    n: int
    median: float
    p25: float
    p75: float
    min: float
    max: float


class HistoryStats(MultipleStats):
    current: float | None = None     # today's multiple, when available
    percentile: float | None = None  # share of history at or below today's multiple


class PeerRow(Strict):
    ticker: str
    name: str | None
    price: float
    market_cap: float  # $M
    multiples: dict[str, float | None]
    flags: list[str]


class SkippedPeer(Strict):
    ticker: str
    reason: str


class PeerSet(Strict):
    source: Literal["default", "custom"]
    rows: list[PeerRow]
    skipped: list[SkippedPeer]
    stats: dict[str, MultipleStats | None]


class SeriesPoint(Strict):
    """One point of a company's own multiple history; a multiple is null when not meaningful, absent when not computed
    for this model (financials carry only P/E, P/B and P/TBV)."""
    date: str
    pe: float | None = None
    pb: float | None = None
    ptbv: float | None = None
    ps: float | None = None
    ev_sales: float | None = None
    ev_ebitda: float | None = None
    ev_ebit: float | None = None
    ev_fcf: float | None = None


class MultipleHistory(Strict):
    series: list[SeriesPoint]
    stats: dict[str, HistoryStats | None]


class Implied(Strict):
    peers: dict[str, Range | None]
    history: dict[str, Range | None]


class FieldBar(Range):
    label: str
    kind: Literal["dcf", "peer", "history", "range52w", "blend"]


class FootballField(Strict):
    bars: list[FieldBar]
    price: float


class Blended(Range):
    dcf_weight: float
    relative: RangeWithBasis | None


class RelativeReady(Strict):
    status: Literal["ready"]
    ticker: str
    price: float
    as_of: str
    metrics: dict[str, float | None]
    multiples: dict[str, float | None]
    peers: PeerSet
    history: MultipleHistory
    implied: Implied
    relative_value: RangeWithBasis | None
    warnings: list[str]
    dcf: Range
    dcf_source: Literal["live", "defaults"]
    football_field: FootballField
    blended: Blended


class RelativeNotReady(Strict):
    status: Literal["unsupported"]
    reason: str
    ticker: str
    name: str | None = None
    sector_model: str | None = None


RelativeView = RelativeReady | RelativeNotReady


class PeersView(Strict):
    source: Literal["default", "custom"]
    tickers: list[str]
    skipped: list[SkippedPeer]
    override: list[str] | None


class PeersPutResult(Strict):
    source: Literal["default", "custom"]
    override: list[str] | None


# ---- search, health, status

class TickerHit(Strict):
    ticker: str
    name: str


class Health(Strict):
    ok: bool


class ReadinessCheck(Strict):
    name: str
    ok: bool
    required: bool  # a failed required check makes the process not ready (503); advisory checks only inform
    detail: str


class Readiness(Strict):
    ready: bool
    checks: list[ReadinessCheck]


class RatePointOut(Strict):
    value: float   # decimal: 0.0425 = 4.25%
    as_of: str     # ISO date of the observation
    source: str    # series and provider, e.g. "FRED DGS30"


class MarketRates(Strict):
    """Treasury curve by tenor, 10y breakeven inflation and the Baa spread (#109); a missing series is null."""
    curve: dict[str, RatePointOut]
    breakeven_10y: RatePointOut | None
    baa_spread: RatePointOut | None
    notes: list[str]


class SystemStatus(Strict):
    normalizer_version: int
    caches: dict[str, dict[str, int | float]]  # per cache: size, maxsize, TTLs, in_flight and hit/miss counters
    upstream: dict[str, dict[str, int | float]]  # per rate limiter: rate, burst, requests and waits
