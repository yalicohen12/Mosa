import { useMemo, useRef } from 'react'
import type { StatementColumn } from '../api/types'
import { growthSeries, median } from '../financials'
import { statementOption, type StatementSeries } from '../charts/statementOption'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { chartHeight, ChartFrame } from './ChartFrame'

type V = Record<string, number | null | undefined>
const get = (c: StatementColumn, k: string) => (c.values as V)[k] ?? null
const sum = (c: StatementColumn, ks: string[]) => { const xs = ks.map((k) => get(c, k)).filter((x): x is number => x != null); return xs.length ? xs.reduce((a, b) => a + b, 0) : null }
const ratio = (a: number | null, b: number | null) => (a == null || !b ? null : (a / b) * 100)
const B = (v: number | null) => (v == null ? null : v / 1e9)
const M = (v: number | null) => (v == null ? null : v / 1e6)

interface Spec { id: string; plain?: boolean; title: string; sub: string; unit: string; bars?: (c: StatementColumn) => [string, number | null][]; lines?: (c: StatementColumn) => [string, number | null][] }

const SPECS: Spec[] = [
  { id: 'rev', title: 'Revenue and margins', sub: 'bars: revenue; lines: gross and EBIT margin', unit: 'B',
    bars: (c) => [['Revenue', B(get(c, 'revenue'))]],
    lines: (c) => [['EBIT margin', ratio(get(c, 'ebit'), get(c, 'revenue'))], ['Gross margin', ratio(get(c, 'gross_profit'), get(c, 'revenue'))]] },
  { id: 'profit', title: 'Profit', sub: 'operating income and net income', unit: 'B',
    bars: (c) => [['EBIT', B(get(c, 'ebit'))], ['Net income', B(get(c, 'net_income'))]] },
  { id: 'cash', title: 'Cash flow', sub: 'operating cash flow, capex and free cash flow', unit: 'B',
    bars: (c) => [['Operating cash flow', B(get(c, 'cfo'))], ['Capex', B(get(c, 'capex'))], ['Free cash flow', B(get(c, 'fcf'))]] },
  { id: 'bs', title: 'Cash and debt', sub: 'cash and investments against borrowings and finance leases', unit: 'B',
    bars: (c) => [['Cash and investments', B(sum(c, ['cash', 'short_term_investments', 'long_term_securities']))], ['Debt', B(sum(c, ['debt_current', 'debt_noncurrent', 'finance_leases']))]] },
  { id: 'sh', plain: true, title: 'Diluted shares', sub: 'millions; falling means buybacks outpace issuance', unit: 'M',
    lines: (c) => [['Diluted shares', M(get(c, 'diluted_shares'))]] },
  { id: 'ret', title: 'Margins and cash conversion', sub: 'net margin, FCF margin', unit: 'B',
    lines: (c) => [['Net margin', ratio(get(c, 'net_income'), get(c, 'revenue'))], ['FCF margin', ratio(get(c, 'fcf'), get(c, 'revenue'))]] },
]

interface Show { growth: boolean; median: boolean }

function StatementChart({ spec, cols, show }: { spec: Spec; cols: StatementColumn[]; show: Show }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const height = chartHeight(compact, 260, 230)
  const tones = [t.accent, t['chart-line'], t.muted]
  const built = useMemo(() => {
    const labels = cols.map((c) => c.label)
    const collect = (f?: (c: StatementColumn) => [string, number | null][]): StatementSeries[] => {
      if (!f) return []
      const names = f(cols[0]).map(([n]) => n)
      return names.map((name, i) => ({ name, color: tones[i % tones.length], data: cols.map((c) => f(c)[i][1]) }))
    }
    const bars = collect(spec.bars), lines = collect(spec.lines)
    // growth = YoY % of the first bar series (margins and share counts have no growth view); median = of the first plotted series
    if (show.growth && bars.length) lines.push({ name: `${bars[0].name} growth (YoY)`, color: t.warn, data: growthSeries(cols, bars[0].data) })
    return { labels, bars, lines, median: show.median ? median((bars[0] ?? lines[0])?.data ?? []) : null }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cols, spec, t, show])
  const option = useMemo(() => statementOption({ t, ...built, unit: spec.unit, compact, linesArePercent: !spec.plain }), [t, built, spec.unit, spec.plain, compact])
  const ref = useEChart(option, undefined, box)
  const all = [...built.bars, ...built.lines]
  const has = all.some((s) => s.data.some((v) => v != null))
  const table = useMemo(() => ({
    caption: spec.title, head: ['Period', ...all.map((s) => s.name)],
    rows: built.labels.map((l, i) => [l, ...all.map((s) => (s.data[i] == null ? '–' : (Math.round((s.data[i] as number) * 10) / 10).toLocaleString('en-US')))]),
  }), [built, spec.title]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <ChartFrame chartRef={ref} option={option} title={spec.title} sub={spec.sub} height={height} status={has ? 'ready' : 'empty'}
      message="Not reported in the filings." aria={`${spec.title}: ${spec.sub}, ${built.labels[0]} to ${built.labels[built.labels.length - 1]}`} table={table} />
  )
}

/** Charts of the statement table below, for the same periods; two per row on wide screens. */
export function FinancialCharts({ cols, show }: { cols: StatementColumn[]; show: Show }) {
  if (cols.length === 0) return null
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-3.5 min-[900px]:grid-cols-2">
      {SPECS.map((s) => <StatementChart key={s.id} spec={s} cols={cols} show={show} />)}
    </div>
  )
}
