import type { AnyReady, Assumptions, ReverseSolve, RIAssumptions } from './api/types'
import { fmtPct, fmtUsd } from './format'
import type { ScenarioName } from './store'
import { explain, VERDICT_LABEL, verdictOf, type Implied, type Verdict } from './verdict'

// ---- Tabs: Summary is the landing tab; every older URL keeps working ----
export const TAB_IDS = ['summary', 'overview', 'dcf', 'mc', 'rel', 'financials', 'quality'] as const
export type Tab = (typeof TAB_IDS)[number]
export const DEFAULT_TAB: Tab = 'summary'
/** `/c/AAPL` and unknown tabs redirect to the default tab (query string kept by the caller); old deep links (/dcf, /mc, ...) resolve as before. */
export const resolveTab = (tab?: string): { active: Tab; redirect: boolean } => {
  const active = TAB_IDS.find((t) => t === tab)
  return { active: active ?? DEFAULT_TAB, redirect: !active }
}

// ---- The numbers the Summary tab, the sticky bar and the mobile sheet all show ----
export interface Driver { key: string; label: string; value: string; note?: string; tab: Tab; field: string }
export interface SummaryVM {
  ticker: string; name: string; sector: string; industry: string; asOf: string
  price: number
  model: 'fcff' | 'ri'
  value: number
  valueName: string // "Base value" ...
  bear: number; bull: number
  verdict: Verdict
  sentence: string | null
  drivers: Driver[]
}

const NAMES = { base: ['Base value', 'our base value'], bear: ['Bear value', 'our bear value'], bull: ['Bull value', 'our bull value'], custom: ['Your value', 'your value'] } as const

const implied = (s: ReverseSolve | { solved: boolean; implied: number | null; current: number } | undefined, noun: string): Implied | null =>
  s?.solved && s.implied != null ? { noun, implied: s.implied, current: s.current } : null

export function buildVM(company: AnyReady, scenario: ScenarioName, live: { value?: number; reverse?: Implied | null }, drivers: Driver[]): SummaryVM {
  const sv = company.scenario_values
  const value = live.value ?? sv[scenario === 'custom' ? 'base' : scenario]
  const [valueName, who] = NAMES[scenario]
  const verdict = verdictOf(company.price, value, company.reliability)
  return {
    ticker: company.ticker, name: company.name, sector: company.sector ?? '', industry: company.industry ?? '', asOf: company.as_of, price: company.price,
    model: company.model === 'ri' ? 'ri' : 'fcff',
    value, valueName, bear: sv.bear, bull: sv.bull, verdict,
    sentence: verdict.kind === 'nm' ? null : explain(company.price, value, who, live.reverse),
    drivers,
  }
}

type Reverse = Parameters<typeof implied>[0]
export const fcffImplied = (r: Record<string, Reverse> | null | undefined) => implied(r?.revenue_growth_y1, 'year-one revenue growth')
export const riImplied = (r: Record<string, Reverse> | null | undefined) => implied(r?.roe_end, 'sustainable ROE')

export function fcffDrivers(a: Assumptions | null, wacc: number | undefined, prov: Record<string, string>): Driver[] {
  if (!a) return []
  const override = a.wacc_override != null
  return [
    { key: 'g', label: 'Revenue growth, year 1', value: fmtPct(a.revenue_growth_y1), note: prov.revenue_growth_y1, tab: 'dcf', field: 'revenue_growth_y1-n' },
    { key: 'm', label: 'Target EBIT margin', value: fmtPct(a.ebit_margin_target), note: prov.ebit_margin_target, tab: 'dcf', field: 'ebit_margin_target-n' },
    { key: 'd', label: 'Discount rate (WACC)', value: fmtPct(override ? a.wacc_override : wacc, 2), note: override ? 'Manual override' : `Computed. Beta: ${prov.beta ?? 'default'}`, tab: 'dcf', field: override ? 'wacc_override-n' : 'beta-n' },
  ]
}
export function riDrivers(a: RIAssumptions | null, prov: Record<string, string>): Driver[] {
  if (!a) return []
  return [
    { key: 'roe', label: 'Sustainable ROE', value: fmtPct(a.roe_end), note: prov.roe_end, tab: 'dcf', field: 'roe_end-n' },
    { key: 'ke', label: 'Cost of equity (Ke)', value: fmtPct(a.cost_of_equity, 2), note: prov.cost_of_equity, tab: 'dcf', field: 'cost_of_equity-n' },
    { key: 'pay', label: 'Payout ratio', value: fmtPct(a.payout), note: prov.payout, tab: 'dcf', field: 'payout-n' },
  ]
}

/** The one sentence read out when a valuation settles (#80): value, price and verdict, never the drag frames. */
export const settledText = (vm: SummaryVM) =>
  vm.verdict.kind === 'nm'
    ? `${vm.ticker}: ${VERDICT_LABEL.nm}.`
    : `${vm.ticker} ${vm.valueName.toLowerCase()} ${fmtUsd(vm.value)}, price ${fmtUsd(vm.price)}: ${VERDICT_LABEL[vm.verdict.kind]}.`
