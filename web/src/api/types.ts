// Hand-derived from app/engine/schemas.py. Rates are decimals, money USD millions.
export interface Assumptions {
  horizon_years: number
  revenue_growth_y1: number
  revenue_growth_end: number | null
  growth_path: number[] | null
  ebit_margin_start: number
  ebit_margin_target: number
  margin_converge_years: number
  tax_rate: number
  da_pct_rev_start: number
  da_pct_rev_end: number
  capex_pct_rev_start: number
  capex_pct_rev_end: number
  nwc_pct_delta_rev: number
  sbc_pct_rev: number
  sbc_treatment: 'expense' | 'addback'
  wacc_override: number | null
  risk_free: number
  beta: number
  equity_risk_premium: number
  specific_premium: number
  cost_of_debt_pretax: number
  debt_weight: number
  terminal_method: 'gordon' | 'exit_multiple'
  terminal_growth: number
  exit_ebitda_multiple: number
  mid_year: boolean
}
export type Scenario = 'bear' | 'base' | 'bull'
export type ScenarioSet = Record<Scenario, Assumptions>

export interface ForecastRow {
  year_index: number
  fiscal_year: number
  revenue: number
  growth: number
  ebit_margin: number
  ebit: number
  taxes: number
  nopat: number
  da: number
  capex: number
  delta_nwc: number
  sbc_addback: number
  fcff: number
  discount_period: number | null
  discount_factor: number | null
  pv_fcff: number | null
}
export interface TerminalInfo {
  method: string
  tv_gordon: number | null
  tv_exit: number
  tv_used: number
  implied_exit_multiple: number | null
  implied_growth: number | null
  pv_tv: number
  tv_share_of_ev: number | null
}
export interface Bridge {
  debt: number
  leases: number
  minorities: number
  preferred: number
  cash_and_investments: number
  /** Equity-method stakes at book, added to equity (absent in older responses). */
  equity_investments?: number
  /** Net pension and retiree-medical liability x (1 - tax rate), deducted (absent in older responses). */
  pension_deficit_after_tax?: number
  net_adjustments: number
}
export interface ReverseSolve {
  solved: boolean
  implied: number | null
  current: number
  reason: string | null
}
export type ReverseKey = 'revenue_growth_y1' | 'ebit_margin_target' | 'wacc' | 'terminal_growth'
export interface ValuationResult {
  ticker: string
  as_of: string
  currency: 'USD'
  wacc: number
  terminal_growth: number
  terminal_method: string
  forecast: ForecastRow[]
  forecast_terminal: ForecastRow | null
  sum_pv_fcff: number
  terminal: TerminalInfo
  enterprise_value: number
  bridge: Bridge
  equity_value: number
  diluted_shares: number
  value_per_share: number
  price: number | null
  upside: number | null
  margin_of_safety: number | null
  reverse: Partial<Record<ReverseKey, ReverseSolve>> | null
  warnings: string[]
}

export type SensParam = 'wacc' | 'terminal_growth' | 'revenue_growth_y1' | 'ebit_margin_target' | 'exit_ebitda_multiple' | 'cost_of_equity' | 'roe_end'
export interface AxisSpec {
  param: SensParam
  center?: number | null
  step: number
  n: number
}
export interface SensitivityRequest {
  model?: Model
  assumptions: Assumptions | RIAssumptions
  x?: AxisSpec
  y?: AxisSpec
}
export interface SensitivityGrid {
  x: { param: string; values: number[] }
  y: { param: string; values: number[] }
  values: (number | null)[][] // [y][x] $/share
  upside: (number | null)[][]
  price: number | null
  base_cell: [number, number] // [y_idx, x_idx]
  /** why a cell has no value ([y][x]): growth_above_risk_free | spread_too_small | invalid; null where the cell has a value */
  na_reason?: (string | null)[][] | null
}

export interface HistoryRow {
  label: string
  revenue: number
  ebit_margin: number
  fcf: number
  capex_pct: number
  da_pct: number
}
export interface DataQuality {
  field: string
  severity: 'info' | 'warn' | 'critical'
  msg: string
}
export interface Reliability {
  level: 'ok' | 'low' | 'unusable'
  reasons: string[]
}
export interface LatestFiling {
  form: '10-K' | '10-Q'
  filed: string
  period_end: string
  fiscal_year: number
  fiscal_quarter: number | null
}
/** What a company's numbers are built from (POST /companies/{t}/refresh returns a new one). */
export interface DataVersion {
  normalizer: number
  latest_filing: LatestFiling | null
  fundamentals_as_of: string
  prices_as_of: string
}
export interface CompanyReady {
  data_version?: DataVersion
  reliability?: Reliability
  status: 'ready'
  model?: 'fcff'
  ticker: string
  name: string
  sector: string
  industry: string
  sector_model: string
  as_of: string
  price: number
  price_history: [string, number][]
  history: HistoryRow[]
  data_quality: DataQuality[]
  default_assumptions: ScenarioSet
  default_provenance: Record<string, string>
  scenario_values: Record<Scenario | 'blended', number>
  limits: Record<string, [number, number]>
  min_wacc_spread: number
}
export interface CompanyUnsupported {
  status: 'unsupported'
  ticker: string
  name: string
  reason: string
}
export type Company = CompanyReady | CompanyRI | CompanyUnsupported
export type AnyReady = CompanyReady | CompanyRI
export interface TickerHit {
  ticker: string
  name: string
}

// ---- Monte Carlo (app/engine/schemas.py) ----
export type MCVarName = 'revenue_growth_y1' | 'ebit_margin_target' | 'wacc' | 'terminal_growth' | 'exit_ebitda_multiple' | 'capex_pct_rev' | 'roe_start' | 'roe_end' | 'payout' | 'cost_of_equity'
export interface MCVariable {
  name: MCVarName
  dist: 'normal' | 'triangular'
  center: number
  sd?: number | null
  low?: number | null
  high?: number | null
  min?: number | null
  max?: number | null
}
export interface MCCorrelation { a: MCVarName; b: MCVarName; rho: number }
export interface MCConfig { variables: MCVariable[]; correlations: MCCorrelation[] }
export interface MCTornadoRow {
  variable: MCVarName
  low_input: number
  high_input: number
  low_value: number
  high_value: number
  spearman: number
  variance_share: number
}
export interface MCResult {
  n: number
  seed: number
  price: number | null
  current_value: number
  mean: number
  std: number
  percentiles: Record<'p5' | 'p10' | 'p25' | 'p50' | 'p75' | 'p90' | 'p95', number>
  prob_above_price: number | null
  expected_return: number | null
  price_percentile: number | null
  histogram: { edges: number[]; counts: number[] }
  tornado: MCTornadoRow[]
  rejection_rate: number
  median_tv_share: number | null
  breakeven: Partial<Record<MCVarName, ReverseSolve>> | null
  config: MCConfig
  warnings: string[]
}

// ---- Relative valuation ----
export type MultipleKey = 'pe' | 'pb' | 'ptbv' | 'ps' | 'ev_sales' | 'ev_ebitda' | 'ev_ebit' | 'ev_fcf'
export type Multiples = Record<MultipleKey, number | null>
export interface MultStats { n: number; median: number; p25: number; p75: number; min: number; max: number }
export interface HistStats extends MultStats { current?: number; percentile?: number }
export interface Range3 { low: number; mid: number; high: number }
export interface PeerRow { ticker: string; name: string; price: number; market_cap: number; multiples: Multiples; flags?: string[] }
export interface SkippedPeer { ticker: string; reason: string }
export type BarKind = 'dcf' | 'peer' | 'history' | 'range52w' | 'blend'
export interface FieldBar extends Range3 { label: string; kind: BarKind }
export interface RelativeReady {
  status: 'ready'
  ticker: string
  price: number
  as_of: string
  metrics: Record<MultipleKey, number | null>
  multiples: Multiples
  peers: { source: 'default' | 'custom'; rows: PeerRow[]; skipped: SkippedPeer[]; stats: Record<MultipleKey, MultStats | null> }
  history: { series: ({ date: string } & Multiples)[]; stats: Record<MultipleKey, HistStats | null> }
  implied: { peers: Record<MultipleKey, Range3 | null>; history: Record<MultipleKey, Range3 | null> }
  relative_value: (Range3 & { basis: MultipleKey[] }) | null
  dcf: Range3 | null
  /** live: valued from the assumptions sent with POST; defaults: the default scenario values (GET) */
  dcf_source?: 'live' | 'defaults'
  football_field: { bars: FieldBar[]; price: number }
  blended: (Range3 & { dcf_weight: number; relative: (Range3 & { basis: MultipleKey[] }) | null }) | null
  warnings: string[]
}
export interface RelativeUnsupported { status: 'unsupported'; ticker: string; name: string; reason: string }
export type Relative = RelativeReady | RelativeUnsupported
export interface PeersPut { source: 'default' | 'custom'; override: string[] | null }

// ---- Residual income (financials), docs/specs/phase-5-contract.md ----
export type Model = 'fcff' | 'ri'
export interface RIAssumptions {
  horizon_years: number
  roe_start: number
  roe_end: number
  payout: number
  cost_of_equity: number
  terminal_growth: number
  use_tangible: boolean
  persistence: number
  risk_free: number
}
export type RIScenarioSet = Record<Scenario, RIAssumptions>
export interface RIHistoryRow {
  label: string
  book_value_ps: number
  tangible_bv_ps: number
  eps: number
  roe: number | null
  rotce: number | null
  payout: number | null
}
export interface CompanyRI {
  data_version?: DataVersion
  reliability?: Reliability
  status: 'ready'
  model: 'ri'
  ticker: string
  name: string
  sector: string
  industry: string
  as_of: string
  price: number
  price_history: [string, number][]
  history: RIHistoryRow[]
  default_assumptions: RIScenarioSet
  default_provenance: Record<string, string>
  scenario_values: Record<Scenario | 'blended', number>
  data_quality: DataQuality[]
}
export interface RIRow { year: number; roe: number; bv_open: number; ri: number; pv: number }
export interface RIValuation {
  value_per_share: number
  bv0: number
  tv_pv: number
  tv_share: number
  rows: RIRow[]
  margin_of_safety: number | null
  reverse: { roe_end?: { solved: boolean; implied: number | null; current: number }; cost_of_equity?: { solved: boolean; implied: number | null; current: number } } | null
}

export interface RerunStep { group: string; label: string; value_before: number; value_after: number; delta: number }
export interface RerunPoint { value_per_share: number; price: number | null; price_as_of: string | null; data_version: string; margin_of_safety: number | null }
/** A snapshot's thesis re-run on today's data; steps sum exactly to now - then (fixed order, see notes). */
export interface Rerun {
  snapshot_id: string
  ticker: string
  created_at: string
  then: RerunPoint
  now: RerunPoint
  steps: RerunStep[]
  mos_value_effect: number | null
  mos_price_effect: number | null
  defaults_value_now: number
  notes: string[]
}

/** One watched company. value = today's scenario-weighted default value; new_filing = filed since you last looked. */
export interface WatchRow {
  ticker: string
  name: string | null
  price: number | null
  value: number | null
  margin_of_safety: number | null
  latest_filing: string | null
  seen_filing: string | null
  new_filing: boolean
  added_at: string
  last_snapshot_at: string | null
  last_snapshot_value: number | null
  error: string | null
}

/** theses = watched companies with a snapshot; kept_current = of those, re-checked since their latest filing (or it is < 30 days old). */
export interface Watchlist {
  rows: WatchRow[]
  theses: number
  kept_current: number
}

/** A named, editable assumption set saved for one company ("my bull case"). */
export interface SavedScenario {
  id: string
  ticker: string
  name: string
  assumptions: Assumptions | RIAssumptions
  created_at: string
  updated_at: string
}

/** A saved valuation: the server recomputed value_per_share from these assumptions when it was saved. */
export interface Snapshot {
  id: string
  ticker: string
  kind: 'manual' | 'auto'
  label: string | null
  note: string | null
  assumptions: Assumptions | RIAssumptions
  data_version: string
  engine_version: string
  price: number | null
  price_as_of: string | null
  value_per_share: number
  created_at: string
}

export type BaseRateMetric = 'rev_cagr_1y' | 'rev_cagr_5y' | 'ebit_margin' | 'capex_pct_rev'

/** One outside-view distribution: company-years of US filers in a size/industry peer group (GET /api/companies/{t}/baserates). */
export interface BaseRate {
  metric: string
  group: { bucket: string | null; sic2: number | null; label: string; widened: boolean }
  n: number
  min_n: number
  percentiles: Record<string, number> | null
  quantiles: number[] | null // p1..p99; null when n < min_n
  first_year: number | null
  last_year: number | null
}

export interface CompanyBaseRates {
  available: boolean
  reason: string | null // universe_not_built | not_applicable_financials
  as_of: string | null
  note: string
  bucket: string | null
  sic2: number | null
  metrics: Partial<Record<BaseRateMetric, BaseRate>>
}

// ---- Financial statements (GET /api/companies/{t}/financials) ----
export type StatementKind = 'income' | 'balance' | 'cashflow'
export interface StatementLine { key: string; label: string; statement: StatementKind }
export interface StatementColumn {
  label: string
  kind: 'FY' | 'Q' | 'TTM'
  end: string
  fiscal_year: number
  fiscal_quarter: number | null
  filed: string
  /** some flow value is computed from year-to-date filings (e.g. Q4 = FY - 9M) rather than reported */
  derived: boolean
  /** whole USD; diluted_shares is a share count; null = not reported */
  values: Record<string, number | null>
}
export interface StatementNote { line: string; severity: string; message: string; period_end: string | null }
export interface Financials {
  ticker: string
  name: string
  currency: string
  unit: string
  lines: StatementLine[]
  annual: StatementColumn[]
  quarterly: StatementColumn[]
  ttm: StatementColumn | null
  notes: StatementNote[]
}
