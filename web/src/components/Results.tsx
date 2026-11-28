import { memo, type ReactNode } from 'react'
import { useShallow } from 'zustand/react/shallow'
import type { CompanyReady, ForecastRow, ReverseKey, ValuationResult } from '../api/types'
import { Card, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'
import { fmtM, fmtPct, fmtUsd, fmtX } from '../format'
import type { Note } from '../dataQuality'
import { useAssumptions } from '../store'
import { AnimatedNumber, SPRING } from '../motion'
import { BridgeTable, ReverseTable, Sub, TvBar, type BridgeRow } from './Bits'
import { METHOD } from '../methodAnchors'
import { HowLink } from './HowLink'
import { Term } from './Term'
import { reverseStory } from '../narrative'
import { ChangeMyMind } from './ChangeMyMind'
import type { TermId } from '../glossary'
import { CompanyHeaderView } from './Header'

export const TV_WARN = 0.75
const num = (n: number | null | undefined, f: (x: number) => string = fmtM): ReactNode =>
  n == null ? '–' : f(n)

/** Memoised, and subscribed only to the scenario fields it shows: a slider drag does not re-render the header until a new result arrives (#77). */
export const CompanyHeader = memo(function CompanyHeader({ company, result, notes, invalid, estimate }: { company: CompanyReady; result?: ValuationResult; notes: Note[]; invalid?: boolean; estimate?: number | null }) {
  const store = useAssumptions(useShallow((s) => ({ scenario: s.scenario, origin: s.origin, prev: s.prev, undo: s.undo, reset: s.reset, applyScenario: s.applyScenario })))
  const tv = result?.terminal.tv_share_of_ev
  return (
    <CompanyHeaderView
      company={company} notes={notes} store={store} model="fcff" invalid={invalid} estimate={estimate}
      value={result?.value_per_share} upside={result?.upside} mos={result?.margin_of_safety}
      tvBadge={tv != null && tv > TV_WARN ? `Terminal value is ${fmtPct(tv, 0)} of EV` : null}
    />
  )
})

// result cards depend only on the valuation result: memoised so the drag frames between results skip them (#77)
export const ValuationSummary = memo(function ValuationSummary({ r }: { r: ValuationResult }) {
  const b = r.bridge, t = r.terminal
  const share = t.tv_share_of_ev ?? 0
  const rows: BridgeRow[] = [
    ['Σ PV of FCFF', fmtM(r.sum_pv_fcff), false, 'fcff'],
    ['PV of terminal value', fmtM(t.pv_tv), false, 'terminal_value'],
    ['Enterprise value', fmtM(r.enterprise_value), true, 'enterprise_value'],
    ['− Debt', fmtM(b.debt)],
    ['− Leases', fmtM(b.leases)],
    ['− Minorities', fmtM(b.minorities)],
    ['− Preferred', fmtM(b.preferred)],
    ...(b.pension_deficit_after_tax ? [['− Pension deficit (after tax)', fmtM(b.pension_deficit_after_tax)] satisfies BridgeRow] : []),
    ['+ Cash & investments', fmtM(b.cash_and_investments)],
    ...(b.equity_investments ? [['+ Equity-method investments', fmtM(b.equity_investments)] satisfies BridgeRow] : []),
    ['Equity value', fmtM(r.equity_value), true, 'equity_value'],
    ['÷ Diluted shares (M)', fmtM(r.diluted_shares)],
    ['Value per share', <AnimatedNumber value={r.value_per_share} format={fmtUsd} spring={SPRING.track} />, true, 'value_per_share'],
  ]
  return (
    <Card>
      <CardTitle>Valuation bridge <Sub>USD millions</Sub></CardTitle>
      <BridgeTable rows={rows} label="Valuation bridge" />
      <TvBar share={share} warnAt={TV_WARN} text={`Terminal value is ${fmtPct(share, 0)} of EV`} aria={`Terminal value ${fmtPct(share, 0)} of enterprise value`} />
      <div className="mt-2 text-muted-foreground">
        Implied exit multiple ≈ {fmtX(t.implied_exit_multiple)} · implied perpetual growth ≈ {fmtPct(t.implied_growth, 2)}
      </div>
    </Card>
  )
})

type RowDef = { label: string; term?: TermId; get: (r: ForecastRow) => ReactNode; hist?: (h: CompanyReady['history'][number]) => ReactNode }
const STICKY = 'sticky left-0 z-[1] bg-card'
export const ForecastTable = memo(function ForecastTable({ r, company }: { r: ValuationResult; company: CompanyReady }) {
  const hist = company.history.filter((h) => h.label !== 'TTM').slice(-3)
  const rows: RowDef[] = [
    { label: 'Revenue', get: (x) => num(x.revenue), hist: (h) => num(h.revenue) },
    { label: 'Growth', get: (x) => num(x.growth, (v) => fmtPct(v)) },
    { label: 'EBIT margin', term: 'ebit_margin', get: (x) => num(x.ebit_margin, (v) => fmtPct(v)), hist: (h) => num(h.ebit_margin, (v) => fmtPct(v)) },
    { label: 'EBIT', get: (x) => num(x.ebit) },
    { label: 'Taxes', get: (x) => num(x.taxes) },
    { label: 'NOPAT', term: 'nopat', get: (x) => num(x.nopat) },
    { label: 'D&A', term: 'da', get: (x) => num(x.da) },
    { label: 'Capex', term: 'capex', get: (x) => num(-x.capex) },
    { label: 'Δ NWC', term: 'nwc', get: (x) => num(-x.delta_nwc) },
    ...(r.forecast.some((x) => x.sbc_addback) ? [{ label: 'SBC add-back', get: (x: ForecastRow) => num(x.sbc_addback) }] : []),
    { label: 'FCFF', term: 'fcff', get: (x) => num(x.fcff), hist: (h) => num(h.fcf) },
    { label: 'Discount factor', term: 'discount_factor', get: (x) => (x.discount_factor == null ? '–' : x.discount_factor.toFixed(4)) },
    { label: 'PV of FCFF', get: (x) => num(x.pv_fcff) },
  ]
  const T = r.forecast_terminal
  const H = 'bg-border/25 text-muted-foreground'
  return (
    <Card>
      <CardTitle>Forecast <Sub>USD millions</Sub></CardTitle>
      <Table aria-label="Forecast" className="whitespace-nowrap text-[.82rem]">
        <thead><tr className="border-b border-border">
          <TableHead scope="col" className={STICKY} />
          {hist.map((h) => <TableHead key={h.label} scope="col" className={H}>{h.label}</TableHead>)}
          {r.forecast.map((x) => <TableHead key={x.year_index} scope="col">FY{x.fiscal_year}</TableHead>)}
          {T && <TableHead scope="col" className="border-l-2 border-border italic">Terminal</TableHead>}
        </tr></thead>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.label}>
              <TableHead scope="row" className={cn(STICKY, 'text-left')}>{row.term ? <Term id={row.term}>{row.label}</Term> : row.label}</TableHead>
              {hist.map((h) => <TableCell key={h.label} className={H}>{row.hist ? row.hist(h) : ''}</TableCell>)}
              {r.forecast.map((x) => <TableCell key={x.year_index}>{row.get(x)}</TableCell>)}
              {T && <TableCell className="border-l-2 border-border italic">{row.get(T)}</TableCell>}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  )
})

const REV: [ReverseKey, string][] = [
  ['revenue_growth_y1', 'Revenue growth, year 1'], ['ebit_margin_target', 'Target EBIT margin'], ['wacc', 'WACC'], ['terminal_growth', 'Terminal growth'],
]
export const ReverseDcfCard = memo(function ReverseDcfCard({ r }: { r: ValuationResult }) {
  const rows = REV.flatMap(([k, label]) => {
    const s = r.reverse?.[k]
    if (!s) return []
    const solved = s.solved && s.implied != null
    return [{ key: k, label, implied: solved ? s.implied ?? null : null, current: s.current, note: s.reason ?? undefined, delta: solved ? (s.implied! - s.current) * 100 : null }]
  })
  return (
    <Card>
      <CardTitle>Reverse DCF <Sub>what the {fmtUsd(r.price)} price implies, one variable at a time</Sub><HowLink to={METHOD.reverse} what="the reverse DCF" /></CardTitle>
      {r.price != null && <p className="mb-2 mt-1">{reverseStory(r.price, rows)}</p>}
      <ReverseTable rows={rows} label="Reverse DCF" />
      <ChangeMyMind className="mt-3" price={r.price} rows={rows.map((x) => ({ key: x.key, label: x.label, unit: 'pct' as const, implied: x.implied, current: x.current }))} />
    </Card>
  )
})
