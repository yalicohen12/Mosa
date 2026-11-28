// API types are generated from the server's pydantic models (ADR 020): web/openapi.json -> src/api/gen/schemas.ts.
// This file only gives them the names the app uses, plus a few UI-side literal unions. Rates are decimals, money USD millions.
import type * as G from './gen/schemas'

export type Assumptions = G.Assumptions
export type Scenario = 'bear' | 'base' | 'bull'
export type ScenarioSet = G.ScenarioSet

export type ForecastRow = G.ForecastRow
export type TerminalInfo = G.TerminalInfo
export type Bridge = G.Bridge
export type ReverseSolve = G.ReverseSolve
export type ReverseKey = 'revenue_growth_y1' | 'ebit_margin_target' | 'wacc' | 'terminal_growth'
export type ValuationResult = G.ValuationResult
/** One typed edit of Assumptions (#98): set / add / mul a field, or path_add / path_set years of growth_path. */
export type PatchOp = G.PatchOp
export type AssumptionPatch = G.AssumptionPatch
export type PatchResult = G.PatchResult
/** POST /companies/{t}/stress: the macro stress templates valued on the given assumptions (#108) */
export type StressReport = G.StressReport
export type StressResult = G.StressResult

export type SensParam = G.AxisSpec['param']
export type AxisSpec = G.AxisSpec
/** The request body the client builds; `model` is a client-side hint the server ignores. */
export type SensitivityRequest = Omit<G.SensitivityRequest, 'x' | 'y'> & { model?: Model; x?: AxisSpec; y?: AxisSpec }
export type SensitivityGrid = G.SensitivityGrid

export type HistoryRow = G.HistoryRow
export type DataQuality = G.DataQualityNote
export type Reliability = G.Reliability
export type LatestFiling = G.LatestFiling
/** What a company's numbers are built from (POST /companies/{t}/refresh returns a new one). */
export type DataVersion = G.DataVersion
export type CompanyReady = G.CompanyReady
export type CompanyUnsupported = G.CompanyUnsupported
export type Company = G.CompanyResponse
export type AnyReady = CompanyReady | CompanyRI
export type TickerHit = G.TickerHit

// ---- Monte Carlo
export type MCVarName = G.MCVariable['name']
export type MCVariable = G.MCVariable
export type MCCorrelation = G.MCCorrelation
export type MCConfig = G.MCConfig
export type MCTornadoRow = G.MCTornadoRow
export type MCResult = G.MCResult
/** bear / base / bull probabilities for the scenario-mixture Monte Carlo (#88) */
export type ScenarioWeights = G.ScenarioWeights

// ---- Relative valuation
export type MultipleKey = 'pe' | 'pb' | 'ptbv' | 'ps' | 'ev_sales' | 'ev_ebitda' | 'ev_ebit' | 'ev_fcf'
export type Multiples = Record<MultipleKey, number | null>
export type MultStats = G.MultipleStats
export type HistStats = G.HistoryStats
export type Range3 = G.Range
export type PeerRow = G.PeerRow
export type SkippedPeer = G.SkippedPeer
export type BarKind = G.FieldBar['kind']
export type FieldBar = G.FieldBar
export type RelativeReady = G.RelativeReady
export type RelativeUnsupported = G.RelativeNotReady
export type Relative = G.RelativeViewResponse
export type PeersPut = G.PeersPutResult

// ---- Residual income (financials), docs/specs/phase-5-contract.md
export type Model = 'fcff' | 'ri'
export type RIAssumptions = G.RIAssumptions
export type RIScenarioSet = G.RIScenarioSet
export type RIHistoryRow = G.RIHistoryRow
export type CompanyRI = G.CompanyRI
export type RIRow = G.RIRow
export type RIValuation = G.RIResult

// ---- saved work
export type RerunStep = G.StepOut
export type RerunPoint = G.RerunPoint
/** A snapshot's thesis re-run on today's data; steps sum exactly to now - then (fixed order, see notes). */
export type Rerun = G.RerunOut
/** One watched company. value = today's scenario-weighted default value; new_filing = filed since you last looked. */
export type WatchRow = G.WatchRowOut
/** theses = watched companies with a snapshot; kept_current = of those, re-checked since their latest filing (or < 30 days old). */
export type Watchlist = G.WatchlistOut
/** A named, editable assumption set saved for one company ("my bull case"). */
export type SavedScenario = G.ScenarioOut
/** A saved valuation: the server recomputed value_per_share from these assumptions when it was saved. */
export type Snapshot = G.SnapshotOut

// ---- base rates
export type BaseRateMetric = 'rev_cagr_1y' | 'rev_cagr_5y' | 'ebit_margin' | 'capex_pct_rev'
/** One outside-view distribution: company-years of US filers in a size/industry peer group. */
export type BaseRate = G.RateOut
export type CompanyBaseRates = G.CompanyBaseRatesOut

// ---- Financial statements (GET /api/companies/{t}/financials)
export type StatementKind = 'income' | 'balance' | 'cashflow'
export type StatementLine = G.LineOut
export type StatementColumn = G.ColumnOut
export type StatementNote = G.NoteOut
export type Financials = G.FinancialsOut
/** What the default assumptions would have said at each past quarter-end (GET /api/companies/{t}/value-history, ADR 029). */
export type ValueHistory = G.ValueHistoryOut
export type ValuePoint = G.ValuePointOut
/** Value-vs-price backtest (GET /api/companies/{t}/value-backtest). */
export type ValueBacktest = G.ValueBacktestOut
export type PortfolioBacktest = G.PortfolioBacktestOut
export type PortfolioToday = G.TodayOut
/** How well the value gap predicted later price moves (GET /api/ic-backtest). */
export type IcBacktest = G.IcBacktestOut
export type Sweep = G.SweepOut
export type Placebo = G.PlaceboOut
export type TradeWalk = G.WalkOut
/** Value per share traced to us-gaap tags and EDGAR filings (GET /api/companies/{t}/provenance, #107, ADR 030). */
export type Provenance = G.Provenance
export type ProvNode = G.ProvNode
export type ProvSource = G.ProvSource
/** Altman Z / Z'', Beneish M and Piotroski F with every component (#105). */
export type QualityReport = G.QualityReport
export type QualityScore = G.Score
export type QualityComponent = G.Component
/** Altman Z'' and Piotroski F percentiles among industry peers (#105). */
export type QualityPeers = G.QualityPeersOut
export type PeerRank = G.PeerRankOut
/** ROIC tree, reinvestment and implied sustainable growth (#118). */
export type RoicTree = G.RoicTree
export type RoicYear = G.RoicYear
/** Decision journal (#116). */
export type JournalEntry = G.JournalEntryOut
export type JournalEntryIn = G.JournalEntryIn
export type Calibration = G.CalibrationReport

// ---- Portable valuation files (mosa.valuation/1, #23)
export type ValuationFile = G.MosaValuationFile
export type FileMonteCarlo = G.FileMonteCarlo
/** A file re-run on today's data; value_now equals file.result.value_per_share when the data is unchanged. */
export type ImportedValuation = G.Imported
