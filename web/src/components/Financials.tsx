import { Fragment, useMemo, useState } from 'react'
import { useFinancials } from '../hooks'
import type { Financials, StatementColumn, StatementKind, StatementLine } from '../api/types'
import { Switch } from '@/components/ui/switch'
import { Label } from '@/components/ui/label'
import { Card, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { cn } from '@/lib/utils'
import { cell, columnsFor, isShares, notesFor, sourceText, type Mode, type Period } from '../financials'
import { fmtM, fmtPct, fmtSignedPct } from '../format'
import { ComputeErrorAlert } from './ErrorAlert'
import { Loading } from './Loading'
import { Sub } from './Bits'
import { FinancialCharts } from './FinancialCharts'

const STICKY = 'sticky left-0 z-[1] bg-card'
const SECTIONS: { id: StatementKind; title: string }[] = [
  { id: 'income', title: 'Income statement' }, { id: 'balance', title: 'Balance sheet' }, { id: 'cashflow', title: 'Cash flow' },
]
const MODE_LABEL: Record<Mode, string> = { value: 'USD millions', common: 'common size: % of revenue (balance sheet: % of total assets)', yoy: 'change vs the same period a year earlier' }

/** Values the valuation actually uses, straight from the normalised SEC filings: no re-derivation in the browser. */
export function FinancialsTab({ ticker }: { ticker: string }) {
  const q = useFinancials(ticker)
  if (q.isPending) return <Loading skeleton="tab">Loading statements…</Loading>
  if (q.error) return <ComputeErrorAlert error={q.error} hasLast={false} onRetry={() => { void q.refetch() }} />
  return <FinancialsView f={q.data} />
}

/** Period toggle, then charts of the statements, then the statement table at the bottom. */
function FinancialsView({ f }: { f: Financials }) {
  const [period, setPeriod] = useState<Period>('annual')
  const [growth, setGrowth] = useState(true)
  const [med, setMed] = useState(true)
  const show = useMemo(() => ({ growth, median: med }), [growth, med])
  const cols = useMemo(() => columnsFor(f, period), [f, period])
  return (
    <div className="flex min-w-0 flex-col gap-3.5">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="mr-auto text-base font-semibold uppercase tracking-wider text-muted-foreground">Trends</h2>
        <div className="flex items-center gap-2">
          <Switch id="fin-growth" checked={growth} onCheckedChange={setGrowth} />
          <Label htmlFor="fin-growth" className="text-[.82rem]">YoY growth</Label>
        </div>
        <div className="flex items-center gap-2">
          <Switch id="fin-median" checked={med} onCheckedChange={setMed} />
          <Label htmlFor="fin-median" className="text-[.82rem]">Median</Label>
        </div>
        <ToggleGroup type="single" value={period} onValueChange={(v) => { if (v) setPeriod(v as Period) }} aria-label="Period">
          <ToggleGroupItem value="annual">Annual + TTM</ToggleGroupItem>
          <ToggleGroupItem value="quarterly">Quarterly</ToggleGroupItem>
        </ToggleGroup>
      </div>
      <FinancialCharts cols={cols} show={show} />
      <Statements f={f} period={period} cols={cols} />
    </div>
  )
}

function Statements({ f, period, cols }: { f: Financials; period: Period; cols: StatementColumn[] }) {
  const [mode, setMode] = useState<Mode>('value')
  const [showSources, setShowSources] = useState(false)
  const anyDerived = cols.some(isDerived)
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <CardTitle className="mb-0 mr-auto">Financial statements <Sub>{MODE_LABEL[mode]}</Sub></CardTitle>
        <ToggleGroup type="single" value={mode} onValueChange={(v) => { if (v) setMode(v as Mode) }} aria-label="Show">
          <ToggleGroupItem value="value">Values</ToggleGroupItem>
          <ToggleGroupItem value="common">Common size</ToggleGroupItem>
          <ToggleGroupItem value="yoy">YoY</ToggleGroupItem>
        </ToggleGroup>
        <div className="flex items-center gap-2">
          <Switch id="fin-sources" checked={showSources} onCheckedChange={setShowSources} />
          <Label htmlFor="fin-sources" className="text-[.82rem]">Link to filings</Label>
        </div>
      </div>
      {cols.length === 0
        ? <p className="text-muted-foreground">No {period} periods in the filings.</p>
        : <StatementTable f={f} cols={cols} mode={mode} links={showSources} />}
      <ul className="mt-3 list-none space-y-1 p-0 text-[.8rem] text-muted-foreground">
        {anyDerived && <li><span aria-hidden="true">* </span>Derived period: at least one flow value is computed from year-to-date filings (for example Q4 = fiscal year minus the first nine months) rather than reported directly.</li>}
        {period === 'annual' && f.ttm && <li>TTM = the last four reported quarters; it is the base the valuation starts from. Year-over-year change is not shown for TTM because it overlaps the last fiscal year.</li>}
        <li>Source: SEC EDGAR XBRL company facts, as normalised by Mosa. Missing values are shown as “–”, never as zero. Hover a value for its XBRL tag and filing; turn on “Link to filings” to open the filing on EDGAR. Values marked <span aria-hidden="true">†</span><span className="sr-only">with a dagger</span> are computed from several facts.</li>
      </ul>
    </Card>
  )
}

function StatementTable({ f, cols, mode, links }: { f: Financials; cols: StatementColumn[]; mode: Mode; links: boolean }) {
  return (
    <Table aria-label="Financial statements" className="whitespace-nowrap text-[.82rem]">
      <thead><tr className="border-b border-border">
        <TableHead scope="col" className={cn(STICKY, 'text-left')}>Line</TableHead>
        {mode === 'value' && <TableHead scope="col"><span className="sr-only">Trend</span></TableHead>}
        {cols.map((c) => (
          <TableHead key={c.label} scope="col" className={cn(c.kind === 'TTM' && 'border-l-2 border-border')}>
            <abbr title={`Period ending ${c.end}, last filed ${c.filed}${isDerived(c) ? '; derived from year-to-date filings' : ''}`} className="no-underline">
              {c.label}{isDerived(c) && <span aria-label=" (derived)">*</span>}
            </abbr>
          </TableHead>
        ))}
      </tr></thead>
      <TableBody>
        {SECTIONS.map((s) => (
          <Fragment key={s.id}>
            <TableRow><TableHead scope="rowgroup" colSpan={cols.length + 2} className={cn(STICKY, 'pt-3 text-left font-semibold')}>{s.title}</TableHead></TableRow>
            {f.lines.filter((l) => l.statement === s.id).map((l) => <Line key={l.key} f={f} line={l} cols={cols} mode={mode} links={links} />)}
          </Fragment>
        ))}
      </TableBody>
    </Table>
  )
}

/** TTM is always a sum of quarters, so only FY/quarter columns are flagged as derived. */
const isDerived = (c: StatementColumn) => c.derived && c.kind !== 'TTM'
const fmtCell = (v: number | null, mode: Mode) =>
  v == null ? '–' : mode === 'common' ? fmtPct(v) : mode === 'yoy' ? fmtSignedPct(v) : fmtM(v / 1e6)

function Line({ f, line, cols, mode, links }: { f: Financials; line: StatementLine; cols: StatementColumn[]; mode: Mode; links: boolean }) {
  const label = isShares(line.key) ? `${line.label} (millions)` : line.label
  return (
    <TableRow>
      <TableHead scope="row" className={cn(STICKY, 'pl-4 text-left font-normal')}>{label}</TableHead>
      {mode === 'value' && <TableCell className="py-0"><Spark values={cols.map((c) => c.values[line.key] ?? null)} /></TableCell>}
      {cols.map((c, i) => {
        const notes = notesFor(f.notes, line.key, c)
        const v = cell(line, cols, i, mode)
        const src = v == null ? undefined : c.sources[line.key]
        const tip = [src && sourceText(src), ...notes.map((n) => n.message)].filter(Boolean).join('\n') || undefined
        const text = fmtCell(v, mode)
        return (
          <TableCell key={c.label} className={cn(c.kind === 'TTM' && 'border-l-2 border-border', notes.length > 0 && 'bg-warn-bg text-warn')}
            title={tip}>
            {links && src?.url
              ? <a href={src.url} target="_blank" rel="noreferrer" className="text-inherit underline decoration-dotted underline-offset-2"
                  aria-label={`${text}, ${line.label} ${c.label}. ${sourceText(src)}. Opens the filing on EDGAR`}>{text}</a>
              : text}
            {src?.derived && c.kind !== 'TTM' && <span aria-hidden="true" className="text-muted-foreground">†</span>}
            {notes.length > 0 && <span className="sr-only"> (data note: {notes.map((n) => n.message).join('; ')})</span>}
          </TableCell>
        )
      })}
    </TableRow>
  )
}

/** Tiny trend line; decorative, the numbers are in the row. */
function Spark({ values }: { values: (number | null)[] }) {
  const pts = values.map((v, i) => [i, v] as const).filter((p): p is readonly [number, number] => p[1] != null)
  if (pts.length < 2) return null
  const ys = pts.map((p) => p[1])
  const lo = Math.min(...ys), hi = Math.max(...ys), w = 56, h = 16, n = values.length - 1 || 1
  const d = pts.map(([i, v], k) => `${k ? 'L' : 'M'}${((i / n) * w).toFixed(1)},${(hi === lo ? h / 2 : h - ((v - lo) / (hi - lo)) * h).toFixed(1)}`).join('')
  return <svg width={w} height={h} aria-hidden="true" className="overflow-visible text-muted-foreground"><path d={d} fill="none" stroke="currentColor" strokeWidth="1.25" /></svg>
}
