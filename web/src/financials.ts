import type { SourceOut } from './api/gen/schemas'
import type { Financials, StatementColumn, StatementLine, StatementNote } from './api/types'

export type Period = 'annual' | 'quarterly'
/** value = reported amount; common = common-size (income/cash flow per $ of revenue, balance sheet per $ of total assets); yoy = change vs the same period a year earlier */
export type Mode = 'value' | 'common' | 'yoy'

/** Annual view ends with the TTM column (the base the valuation starts from); quarterly is the last 12 quarters. */
export const columnsFor = (f: Financials, period: Period): StatementColumn[] =>
  period === 'annual' ? [...f.annual, ...(f.ttm ? [f.ttm] : [])] : f.quarterly

const COMMON_BASE: Record<StatementLine['statement'], string> = { income: 'revenue', cashflow: 'revenue', balance: 'total_assets' }

/** The column one year before `i`: previous FY for annual, the same fiscal quarter of the prior year for quarterly. TTM has none
 *  (it overlaps the last FY), so its year-over-year change is not shown rather than mixing period lengths. */
export function priorYear(cols: StatementColumn[], i: number): StatementColumn | null {
  const c = cols[i]
  if (c.kind === 'TTM') return null
  return cols.slice(0, i).reverse().find((p) => p.kind === c.kind && p.fiscal_year === c.fiscal_year - 1 && p.fiscal_quarter === c.fiscal_quarter) ?? null
}

/** Median of the non-null values; null when there are none. */
export function median(xs: (number | null)[]): number | null {
  const v = xs.filter((x): x is number => x != null).sort((a, b) => a - b)
  if (!v.length) return null
  const m = v.length >> 1
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2
}

/** Year-over-year change in percent of a plotted series (one value per column), null where there is no prior-year column or base. */
export const growthSeries = (cols: StatementColumn[], data: (number | null)[]): (number | null)[] =>
  data.map((v, i) => {
    const j = cols.indexOf(priorYear(cols, i) as StatementColumn), p = j < 0 ? null : data[j]
    return v == null || !p ? null : ((v - p) / Math.abs(p)) * 100
  })

/** The number a cell shows in a mode, or null when it does not apply (no base, no prior period, a share count in common size). */
export function cell(line: StatementLine, cols: StatementColumn[], i: number, mode: Mode): number | null {
  const v = cols[i].values[line.key] ?? null
  if (mode === 'value' || v == null) return v
  if (mode === 'common') {
    if (line.key === 'diluted_shares') return null
    const base = cols[i].values[COMMON_BASE[line.statement]]
    return base ? v / base : null
  }
  const p = priorYear(cols, i)?.values[line.key]
  return p ? (v - p) / Math.abs(p) : null
}

/** Data-quality notes that apply to one cell: the note's period, or every period when it has none. */
export const notesFor = (notes: StatementNote[], line: string, col: StatementColumn) =>
  notes.filter((n) => n.line === line && (n.period_end == null || n.period_end === col.end))

export const isShares = (key: string) => key === 'diluted_shares'

/** "Revenues, 10-K filed 2026-11-03, accession 0000320193-26-000105" (+ how it was derived). */
export function sourceText(s: SourceOut): string {
  const base = `XBRL ${s.tag}, ${s.form || 'filing'}${s.filed ? ` filed ${s.filed}` : ''}${s.accn ? `, accession ${s.accn}` : ''}`
  return s.derived ? `${base}; computed${s.note ? `: ${s.note}` : ''}` : base
}
