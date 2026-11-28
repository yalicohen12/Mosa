import type { DataQuality, Reliability } from './api/types'

export type Severity = DataQuality['severity']
export interface Note { key: string; severity: Severity; label: string; msg: string; why?: string; affects?: string[] }

/** Why a data note matters and which outputs it touches (#56). Keyed by field id (or flag code when there is no field);
 *  the note's own message still says what happened for this company. */
const IMPACT: Record<string, { why: string; affects: string[] }> = {
  da: { why: 'Depreciation and amortization are added back to profit to get cash flow, and are part of EBITDA.', affects: ['free cash flow', 'EV/EBITDA'] },
  ebit: { why: 'Operating income is the starting point of the forecast; if it is derived, one-off items may be mixed in.', affects: ['EBIT margin', 'DCF value', 'EV/EBIT'] },
  ebit_margin: { why: 'The margin path drives operating profit in every forecast year.', affects: ['DCF value'] },
  ebit_margin_start: { why: 'The starting margin sets the first forecast years.', affects: ['DCF value'] },
  ebit_margin_target: { why: 'The target margin is where the business settles; it is one of the largest value drivers.', affects: ['DCF value'] },
  sbc: { why: 'Stock-based pay is a real cost to shareholders; when it is missing, cash flow looks better than it is.', affects: ['free cash flow', 'DCF value'] },
  interest_expense: { why: 'Interest expense sets the cost of debt and the derived operating income.', affects: ['WACC', 'EBIT'] },
  diluted_shares: { why: 'Value per share divides equity value by this count.', affects: ['value per share'] },
  debt: { why: 'Debt is subtracted from enterprise value; a missing figure overstates equity value.', affects: ['equity value', 'value per share', 'EV multiples'] },
  debt_missing: { why: 'Debt is subtracted from enterprise value; a missing figure overstates equity value.', affects: ['equity value', 'value per share', 'EV multiples'] },
  leases: { why: 'Lease liabilities are treated as debt.', affects: ['equity value'] },
  nwc: { why: 'Working capital ties up cash as revenue grows.', affects: ['free cash flow'] },
  capex: { why: 'Capital spending is subtracted from cash flow.', affects: ['free cash flow', 'DCF value'] },
  tax_rate: { why: 'Value is built on after-tax profit.', affects: ['NOPAT', 'DCF value'] },
  beta: { why: 'Beta sets the cost of equity.', affects: ['WACC', 'DCF value'] },
  wacc: { why: 'The discount rate is one of the largest value drivers.', affects: ['DCF value'] },
  terminal_growth: { why: 'Terminal growth drives the terminal value, often more than half of the total.', affects: ['terminal value', 'DCF value'] },
  risk_free: { why: 'The risk-free rate is the base of every discount rate and caps terminal growth.', affects: ['WACC', 'terminal growth'] },
  erp_default: { why: 'The equity risk premium sets the market part of the cost of equity.', affects: ['WACC'] },
  macro_stale: { why: 'The equity risk premium sets the market part of the cost of equity.', affects: ['WACC'] },
  stale_filing: { why: 'The latest figures may be out of date.', affects: ['all values'] },
  ttm_unavailable: { why: 'Without four recent quarters, the forecast starts from the last annual report.', affects: ['starting revenue and margin'] },
  book_value: { why: 'Book value is the anchor of the residual-income model.', affects: ['RI value', 'P/B'] },
}
const impactOf = (field: string) => IMPACT[field] ?? (field.startsWith('ttm_') ? IMPACT.ttm_unavailable : undefined)

const LABELS: Record<string, string> = {
  nwc: 'Working capital', leases: 'Operating leases', da: 'Depreciation & amortisation', ebit: 'Operating income (EBIT)',
  sbc: 'Stock-based compensation', diluted_shares: 'Share count', capex: 'Capital expenditure', risk_free: 'Risk-free rate',
  industry: 'Industry benchmarks', bv: 'Book value', book_value: 'Book value', payout: 'Payout ratio', tax_rate: 'Tax rate',
  beta: 'Beta', erp_default: 'Equity risk premium', macro_stale: 'Equity risk premium', ttm_unavailable: 'Trailing 12 months',
  stale_filing: 'Filing age', bs_imbalance: 'Balance sheet', shares_unit_rescaled: 'Share count',
  cik_no_financials: 'Financial statements', sector_unsupported: 'Sector coverage',
  ri_few_years: 'Earnings history', ri_no_ni: 'Net income', ri_equity_negative: 'Common equity', net_income_common: 'Net income',
  equity_common: 'Common equity',
}
const PREFIXES: [string, string][] = [
  ['stale_data', 'Data freshness'], ['quarter_gap', 'Quarterly data gap'], ['missing', 'Missing data'], ['ttm_', 'Trailing 12 months'],
]
const prettify = (id: string) => { const s = id.replace(/[_:]+/g, ' ').trim(); return s ? s[0].toUpperCase() + s.slice(1) : 'Data note' }

/** Human label for a data-quality field id or flag code (never show the raw id). */
export const dqLabel = (field: string): string =>
  LABELS[field] ?? PREFIXES.find(([p]) => field.startsWith(p))?.[1] ?? prettify(field)

export const SEVERITY_LABEL: Record<Severity, string> = { critical: 'Critical', warn: 'Warning', info: 'Note' }
const RANK: Record<Severity, number> = { critical: 0, warn: 1, info: 2 }

/** Data-quality notes plus engine warnings as one list, worst first. */
export function toNotes(dq: DataQuality[], engineWarnings: string[] = []): Note[] {
  const notes: Note[] = [
    ...dq.map((d, i) => ({ key: `dq${i}`, severity: d.severity, label: dqLabel(d.field), msg: d.msg, ...impactOf(d.field) })),
    ...engineWarnings.map((w, i) => ({ key: `w${i}`, severity: 'warn' as const, label: 'Valuation model', msg: w })),
  ]
  return notes.sort((a, b) => RANK[a.severity] - RANK[b.severity])
}

export const worst = (notes: Note[]): Severity | null => notes[0]?.severity ?? null

export type BadgeLevel = 'ok' | 'info' | 'warn' | 'critical'
const NOUN = { info: 'note', warn: 'warning', critical: 'critical issue' } as const
const plural = (n: number, noun: string) => `${n} ${noun}${n === 1 ? '' : 's'}`

/** Header badge text. Info-only notes read "N notes" (neutral), warnings and critical items say so (the badge colour matches). */
export function badgeText(notes: Note[], rel?: Reliability | null): string {
  const lvl = badgeLevel(notes, rel)
  if (lvl === 'ok') return 'Data OK'
  if (rel?.level === 'unusable') return 'Unreliable data'
  if (rel?.level === 'low') return 'Low confidence'
  return plural(notes.filter((x) => x.severity === lvl).length, NOUN[lvl])
}
export const noteCount = (n: number) => plural(n, 'note')
/** Header badge level; a low/unusable backend reliability verdict overrides the notes. */
export function badgeLevel(notes: Note[], rel?: Reliability | null): BadgeLevel {
  if (rel?.level === 'unusable') return 'critical'
  if (rel?.level === 'low') return 'warn'
  return worst(notes) ?? 'ok'
}
