import type { DataQuality, Reliability } from './api/types'

export type Severity = DataQuality['severity']
export interface Note { key: string; severity: Severity; label: string; msg: string }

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
    ...dq.map((d, i) => ({ key: `dq${i}`, severity: d.severity, label: dqLabel(d.field), msg: d.msg })),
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
