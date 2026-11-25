import { useMemo, useRef } from 'react'
import type { CompanyRI, RIAssumptions, RIValuation } from '../api/types'
import { riBounds } from '../bounds'
import { fmtPct, fmtSignedPct, fmtUsd, mosClass } from '../format'
import { historySeries, roeGapPt, sumPv } from '../ri'
import { useRI } from '../store'
import { axisText, categoryAxis, fmtAxisPct, fmtAxisUsd, tooltip, valueAxis } from '../charts/kit'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { ChartFrame, chartHeight } from './ChartFrame'
import type { Note } from '../dataQuality'
import { Card, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { AnimatedNumber, SPRING } from '../motion'
import { PanelTitle, BridgeTable, ReverseTable, Section, Sub, ToggleField, TvBar, type BridgeRow } from './Bits'
import { CompanyHeaderView } from './Header'
import { ScenarioPicker } from './ScenarioStatus'
import { SliderField, type Unit } from './SliderField'

type NumKey = { [K in keyof RIAssumptions]-?: RIAssumptions[K] extends number ? K : never }[keyof RIAssumptions]
interface Spec { key: NumKey; label: string; step: number; unit: Unit }
const P = (key: NumKey, label: string, step = 0.001): Spec => ({ key, label, step, unit: 'pct' })
const RETURNS: Spec[] = [P('roe_start', 'ROE, first forecast year'), P('roe_end', 'ROE, sustainable (end of fade)'), P('payout', 'Payout (dividends + buybacks) / NI', 0.005)]
const DISCOUNT: Spec[] = [P('cost_of_equity', 'Cost of equity (Ke)'), P('risk_free', 'Risk-free rate')]
const TERMINAL: Spec[] = [P('terminal_growth', 'Terminal growth', 0.0005), { key: 'persistence', label: 'Persistence of excess returns (ω)', step: 0.05, unit: 'num' }]

export const TV_WARN = 0.75

export function RIPanel({ company, errors }: { company: CompanyRI; errors: Record<string, string> }) {
  const { assumptions: a, scenario, defaults, origin, set, applyScenario, resetField, reset } = useRI()
  if (!a || !defaults) return null
  const def = defaults[origin], prov = company.default_provenance
  const field = (s: Spec) => {
    const [min, max] = riBounds(s.key, a)
    return (
      <SliderField key={s.key} id={s.key} label={s.label} unit={s.unit} step={s.step} min={min} max={max}
        value={a[s.key]} def={def[s.key]} provenance={prov[s.key]} error={errors[s.key]}
        onChange={(v) => set(s.key, v)} onReset={() => resetField(s.key)} />
    )
  }
  return (
    <Card as="aside" aria-label="Assumptions" className="sticky top-[calc(var(--verdict-bar-h,0px)+8px)] max-h-[calc(100vh-16px-var(--verdict-bar-h,0px)-var(--notice-h,0px))] overflow-y-auto p-3.5 max-[1099px]:static max-[1099px]:max-h-none">
      <PanelTitle>Assumptions <Sub className="normal-case tracking-normal">residual income</Sub></PanelTitle>
      <ScenarioPicker scenario={scenario} onPick={applyScenario} onReset={reset} />
      {errors._ && <div className="text-[.8rem] text-destructive">{errors._}</div>}
      <Section title="Returns & payout">
        <SliderField id="horizon_years" label="Forecast horizon (years)" unit="int" step={1} min={5} max={10} value={a.horizon_years} def={def.horizon_years}
          provenance={prov.horizon_years} onChange={(v) => set('horizon_years', v)} onReset={() => resetField('horizon_years')} />
        {RETURNS.map(field)}
      </Section>
      <Section title="Cost of equity">{DISCOUNT.map(field)}</Section>
      <Section title="Terminal value & book basis">
        {TERMINAL.map(field)}
        <ToggleField id="use-tangible" checked={a.use_tangible} onChange={(v) => set('use_tangible', v)} title={prov.use_tangible}>Tangible book (else total common equity)</ToggleField>
        {prov.use_tangible && <Sub className="block">{prov.use_tangible}</Sub>}
      </Section>
    </Card>
  )
}

export function RIHeader({ company, result, notes, invalid }: { company: CompanyRI; result?: RIValuation; notes: Note[]; invalid?: boolean }) {
  const store = useRI()
  const up = result && company.price ? result.value_per_share / company.price - 1 : null
  return (
    <CompanyHeaderView
      company={company} notes={notes} store={store} model="ri" invalid={invalid}
      value={result?.value_per_share} upside={up} mos={result?.margin_of_safety}
      tvBadge={result?.tv_share != null && result.tv_share > TV_WARN ? `Terminal value is ${fmtPct(result.tv_share, 0)} of the value` : null}
    />
  )
}

export function RISummary({ r, price }: { r: RIValuation; price: number }) {
  const rows: BridgeRow[] = [
    ['Opening book value / share', fmtUsd(r.bv0)],
    ['Σ PV of residual income', fmtUsd(sumPv(r.rows))],
    ['PV of terminal residual income', fmtUsd(r.tv_pv)],
    ['Value per share', <AnimatedNumber value={r.value_per_share} format={fmtUsd} spring={SPRING.track} />, true],
    ['Price', fmtUsd(price)],
    ['Margin of safety', <span className={mosClass(r.margin_of_safety)}><AnimatedNumber value={r.margin_of_safety} format={fmtSignedPct} spring={SPRING.track} eps={5e-5} /></span>, true],
  ]
  return (
    <Card>
      <CardTitle>Valuation <Sub>USD per share</Sub></CardTitle>
      <BridgeTable rows={rows} label="Valuation" />
      {r.tv_share != null && (  // null when the value per share is not positive: no meaningful share
        <TvBar share={r.tv_share} warnAt={TV_WARN} text={`Terminal value is ${fmtPct(r.tv_share, 0)} of value per share`} aria={`Terminal value ${fmtPct(r.tv_share, 0)} of value per share`} />
      )}
    </Card>
  )
}

export function RIForecastTable({ r }: { r: RIValuation }) {
  return (
    <Card>
      <CardTitle>Residual income forecast <Sub>USD per share; RI = (ROE − Ke) × opening book</Sub></CardTitle>
      <Table aria-label="Residual income forecast" className="whitespace-nowrap text-[.82rem]">
        <thead><tr className="border-b border-border"><TableHead scope="col">Year</TableHead><TableHead scope="col">ROE</TableHead><TableHead scope="col">Opening BV</TableHead><TableHead scope="col">RI</TableHead><TableHead scope="col">PV</TableHead></tr></thead>
        <TableBody>
          {r.rows.map((x) => (
            <TableRow key={x.year}>
              <TableHead scope="row" className="text-left">Y{x.year}</TableHead><TableCell>{fmtPct(x.roe)}</TableCell><TableCell>{fmtUsd(x.bv_open)}</TableCell>
              <TableCell>{fmtUsd(x.ri)}</TableCell><TableCell>{fmtUsd(x.pv)}</TableCell>
            </TableRow>
          ))}
          <TableRow className="italic"><TableHead scope="row" className="text-left">Terminal</TableHead><TableCell /><TableCell /><TableCell /><TableCell>{fmtUsd(r.tv_pv)}</TableCell></TableRow>
        </TableBody>
      </Table>
    </Card>
  )
}

export function RIReverseCard({ r, a, price }: { r: RIValuation; a: RIAssumptions; price: number }) {
  const imp = (r.reverse?.roe_end?.solved ? r.reverse.roe_end.implied ?? null : null)
  const gap = roeGapPt(imp, a.roe_end)
  return (
    <Card>
      <CardTitle>Reverse RI <Sub>what the {fmtUsd(price)} price implies</Sub></CardTitle>
      <ReverseTable label="Reverse RI" rows={[{ key: 'roe_end', label: 'Sustainable ROE', implied: imp, current: a.roe_end, delta: gap }]} />
    </Card>
  )
}

export function RIHistoryChart({ company }: { company: CompanyRI }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const s = useMemo(() => historySeries(company.history), [company.history])
  const option = useMemo(() => {
    const line = (name: string, data: (number | null)[], color: string, y: 0 | 1) => ({
      id: name, name, type: 'line', yAxisIndex: y, data, connectNulls: false, symbolSize: 6, itemStyle: { color },
      lineStyle: { color, width: 2, type: y ? 'dashed' : 'solid' },
    })
    const axis = (fmt: (v: number) => string, split: boolean) => valueAxis(t, fmt, { scale: true, splitLine: { show: split, lineStyle: { color: t.border, opacity: 0.45 } } })
    return {
      grid: { left: 48, right: 48, top: 36, bottom: 24 },
      legend: { top: 0, itemWidth: 14, itemHeight: 8, textStyle: axisText(t) },
      tooltip: tooltip(t, { trigger: 'axis', valueFormatter: (v: number | null) => (v == null ? '–' : Math.abs(v) < 2 ? fmtPct(v) : fmtUsd(v)) }),
      xAxis: categoryAxis(t, s.labels),
      yAxis: [axis(fmtAxisUsd, true), axis(fmtAxisPct, false)],
      series: [
        line('Book value / sh', s.bv, t['chart-line'], 0), line('Tangible BV / sh', s.tbv, t.accent, 0),
        line('ROE', s.roe, t.accent, 1), line('ROTCE', s.rotce, t.warn, 1), line('Payout', s.payout, t.muted, 1),
      ],
    }
  }, [t, s])
  const ref = useEChart(option, undefined, box)
  return (
    <ChartFrame
      chartRef={ref} option={option} height={chartHeight(compact)} status={s.labels.length ? 'ready' : 'empty'} message="No book-value history."
      title="Book value, ROE and payout" sub="fiscal years; solid = $/share (left), dashed = % (right)"
      aria={`Book value per share, ROE, ROTCE and payout history for ${company.ticker}`}
      table={{
        caption: `Book value, ROE and payout history for ${company.ticker}`, head: ['Fiscal year', 'Book value / sh', 'Tangible BV / sh', 'ROE', 'ROTCE', 'Payout'],
        rows: s.labels.map((l, i) => [l, fmtUsd(s.bv[i]), fmtUsd(s.tbv[i]), fmtPct(s.roe[i]), fmtPct(s.rotce[i]), fmtPct(s.payout[i])]),
      }}
    />
  )
}
