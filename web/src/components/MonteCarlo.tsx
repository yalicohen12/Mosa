import { useEffect, useMemo, useState } from 'react'
import type { Model, MCConfig, MCResult, MCVarName, MCVariable, ReverseSolve } from '../api/types'
import { fmtPct, fmtSignedPct, fmtUsd, fmtX, upsideClass } from '../format'
import { addPair, hasPair, isEdited, isStale, mcKey, mcRun, mcReset, MC_VARS, patchVar, removePair, setRho, switchDist } from '../mc'
import { useAssumptions, useMC, useRI } from '../store'
import { useChartTheme, useEChart } from '../theme'
import { LoaderCircle, X } from 'lucide-react'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'
import { AnimatedNumber } from '../motion'
import { Loading } from './Loading'
import { ResultsCol, Split, Sub } from './Bits'

type Unit = 'pct' | 'x'
const toDisp = (v: number, u: Unit) => (u === 'pct' ? +(v * 100).toFixed(2) : +v.toFixed(2))
const fromDisp = (v: number, u: Unit) => (u === 'pct' ? v / 100 : v)
const fmtU = (v: number, u: Unit) => (u === 'pct' ? fmtPct(v) : fmtX(v))

function Num({ label, value, unit, onChange, step = 0.1, optional }: { label: string; value: number | null | undefined; unit: Unit; onChange: (v: number | null) => void; step?: number; optional?: boolean }) {
  const [txt, setTxt] = useState<string | null>(null)
  return (
    <Input
      className="h-7 w-[4.6rem] px-1.5 text-right tabular-nums" type="number" inputMode="decimal" aria-label={label} step={step}
      value={txt ?? (value == null ? '' : toDisp(value, unit))}
      onChange={(e) => {
        setTxt(e.target.value)
        const n = parseFloat(e.target.value)
        if (Number.isFinite(n)) onChange(fromDisp(n, unit))
        else if (optional && e.target.value === '') onChange(null)
      }}
      onBlur={() => setTxt(null)}
    />
  )
}

const GRID = 'grid grid-cols-2 gap-x-2.5 gap-y-1.5 text-[.82rem]'
const CELL = 'flex items-center justify-between gap-1.5 text-muted-foreground'

function VarRow({ v, onChange }: { v: MCVariable; onChange: (p: MCVariable) => void }) {
  const m = MC_VARS[v.name]
  const u = m.unit, step = u === 'pct' ? 0.1 : 0.5
  const set = (p: Partial<MCVariable>) => onChange({ ...v, ...p })
  return (
    <fieldset className="m-0 min-w-0 border-0 border-t border-border p-0 py-2">
      <legend className="pr-1.5 text-[.88rem] font-semibold">{m.label}</legend>
      <div className={GRID}>
        <label className={CELL}>Dist
          <Select value={v.dist} onValueChange={(d) => onChange(switchDist(v, d as MCVariable['dist']))}>
            <SelectTrigger aria-label={`${m.label} distribution`} className="h-7 w-24 px-1.5 text-[.82rem] text-foreground"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="normal">Normal</SelectItem><SelectItem value="triangular">Triangular</SelectItem></SelectContent>
          </Select>
        </label>
        <label className={CELL}>{v.dist === 'normal' ? 'Centre' : 'Mode'} <Num label={`${m.label} centre`} unit={u} step={step} value={v.center} onChange={(x) => x != null && set({ center: x })} /></label>
        {v.dist === 'normal'
          ? <label className={CELL}>Std dev <Num label={`${m.label} standard deviation`} unit={u} step={step / 2} value={v.sd} onChange={(x) => x != null && x > 0 && set({ sd: x })} /></label>
          : <>
            <label className={CELL}>Low <Num label={`${m.label} low`} unit={u} step={step} value={v.low} onChange={(x) => x != null && set({ low: x })} /></label>
            <label className={CELL}>High <Num label={`${m.label} high`} unit={u} step={step} value={v.high} onChange={(x) => x != null && set({ high: x })} /></label>
          </>}
        <label className={CELL}>Min <Num label={`${m.label} min clamp`} unit={u} step={step} optional value={v.min} onChange={(x) => set({ min: x })} /></label>
        <label className={CELL}>Max <Num label={`${m.label} max clamp`} unit={u} step={step} optional value={v.max} onChange={(x) => set({ max: x })} /></label>
      </div>
    </fieldset>
  )
}

function CorrEditor({ cfg, onChange }: { cfg: MCConfig; onChange: (c: MCConfig) => void }) {
  const names = cfg.variables.map((v) => v.name)
  const [a, setA] = useState<MCVarName>(names[0]), [b, setB] = useState<MCVarName>(names[1] ?? names[0])
  const ok = a !== b && !hasPair(cfg, a, b)
  return (
    <div className="border-t border-border pt-2 text-[.82rem]">
      <h3 className="mb-2.5 text-[.95rem]">Correlations</h3>
      {cfg.correlations.length === 0 && <Sub className="block">None: variables are drawn independently, which understates dispersion.</Sub>}
      {cfg.correlations.map((r, i) => (
        <div className="grid grid-cols-[1fr_auto] items-center gap-x-1.5 gap-y-0.5 py-1" key={`${r.a}-${r.b}`}>
          <span>{MC_VARS[r.a].label} ↔ {MC_VARS[r.b].label}</span>
          <Button variant="ghost" size="icon" className="col-start-2 row-start-1" aria-label="Remove pair" onClick={() => onChange(removePair(cfg, i))}><X className="size-3.5" aria-hidden="true" /></Button>
          <input type="range" className="col-start-1 w-full accent-primary" min={-0.95} max={0.95} step={0.05} value={r.rho} aria-label={`Correlation ${MC_VARS[r.a].label} and ${MC_VARS[r.b].label}`} onChange={(e) => onChange(setRho(cfg, i, parseFloat(e.target.value)))} />
          <output className="tabular-nums">{r.rho.toFixed(2)}</output>
        </div>
      ))}
      <div className="mt-1.5 flex flex-col gap-1">
        {([['First variable', a, setA], ['Second variable', b, setB]] as const).map(([lbl, val, setV]) => (
          <Select key={lbl} value={val} onValueChange={(n) => setV(n as MCVarName)}>
            <SelectTrigger aria-label={lbl} className="h-7 w-full px-1.5 text-[.82rem]"><SelectValue /></SelectTrigger>
            <SelectContent>{names.map((n) => <SelectItem key={n} value={n}>{MC_VARS[n].label}</SelectItem>)}</SelectContent>
          </Select>
        ))}
        <Button size="sm" className="self-end" disabled={!ok} onClick={() => onChange(addPair(cfg, a, b))}>Add correlation</Button>
      </div>
    </div>
  )
}

const humanise = (n: string) => MC_VARS[n as MCVarName]?.label ?? n

function Headline({ r }: { r: MCResult }) {
  const p = r.price, med = r.percentiles.p50, p10 = r.percentiles.p10
  const vs = (v: number) => (p ? fmtSignedPct(v / p - 1, 0) + ' vs price' : '')
  return (
    <Card>
      <div className="grid grid-cols-2 items-end gap-4 min-[1100px]:grid-cols-[1.4fr_1fr_1fr_1fr] [&>div]:flex [&>div]:flex-col [&_strong]:text-xl [&_strong]:tabular-nums">
        <div><Sub>P(value &gt; price)</Sub><strong className="!text-[2.6rem] leading-[1.1]"><AnimatedNumber value={r.prob_above_price} format={(n) => fmtPct(n, 0)} eps={5e-4} /></strong></div>
        <div><Sub>Expected return</Sub><strong className={upsideClass(r.expected_return)}><AnimatedNumber value={r.expected_return} format={fmtSignedPct} eps={5e-5} /></strong><Sub className="text-[.78rem]">mean {fmtUsd(r.mean)}</Sub></div>
        <div><Sub>Median value</Sub><strong><AnimatedNumber value={med} format={fmtUsd} /></strong><Sub className="text-[.78rem]">{vs(med)} ({fmtUsd(p)})</Sub></div>
        <div><Sub>P10 downside</Sub><strong><AnimatedNumber value={p10} format={fmtUsd} /></strong><Sub className="text-[.78rem]">{vs(p10)}</Sub></div>
      </div>
      {r.price_percentile != null && <p className="mt-3">The market price sits at the <strong>{Math.round(r.price_percentile * 100)}th percentile</strong> of your distribution.</p>}
    </Card>
  )
}

function PercentileTable({ r }: { r: MCResult }) {
  const rows = [
    ...Object.entries(r.percentiles).map(([k, v]) => ({ label: k.toUpperCase(), v, kind: '' })),
    { label: 'Mean', v: r.mean, kind: 'mean' },
    ...(r.price != null ? [{ label: 'Market price', v: r.price, kind: 'mark' }] : []),
    { label: 'Your DCF value', v: r.current_value, kind: 'mark accent' },
  ].sort((x, y) => x.v - y.v)
  return (
    <Card>
      <CardTitle>Distribution of value per share</CardTitle>
      <Table aria-label="Distribution of value per share" className="text-[.85rem] [&_td]:px-1.5 [&_th]:whitespace-nowrap [&_th]:px-1.5">
        <thead><tr className="border-b border-border"><TableHead scope="col">Percentile</TableHead><TableHead scope="col">$/share</TableHead><TableHead scope="col">vs price</TableHead></tr></thead>
        <TableBody>{rows.map((x) => (
          <TableRow key={x.label} className={cn(x.kind.includes('mark') && 'bg-border/35 font-bold', x.kind.includes('accent') && 'text-primary', x.kind === 'mean' && 'italic')}>
            <TableHead scope="row" className="text-left">{x.label}</TableHead><TableCell>{fmtUsd(x.v)}</TableCell><TableCell>{r.price ? fmtSignedPct(x.v / r.price - 1, 0) : '–'}</TableCell>
          </TableRow>
        ))}</TableBody>
      </Table>
    </Card>
  )
}

function Histogram({ r }: { r: MCResult }) {
  const t = useChartTheme()
  const option = useMemo(() => {
    const { edges, counts } = r.histogram
    const w = (edges[edges.length - 1] - edges[0]) / counts.length
    const mid = counts.map((_, i) => edges[i] + w / 2)
    const lo = edges[0], hi = edges[edges.length - 1]
    const inside = (v: number) => v >= lo && v <= hi
    const line = (v: number, name: string, color: string, type: 'solid' | 'dashed' | 'dotted', label?: { text: string; dy: number }) => ({
      xAxis: v, name, lineStyle: { color, type, width: type === 'solid' ? 1.5 : 1 },
      label: label ? { show: true, formatter: label.text, color, fontSize: 11, position: 'end', distance: 4, offset: [0, label.dy] } : { show: false },
    })
    const lines = [
      line(r.percentiles.p5, 'P5', t.muted, 'dotted'), line(r.percentiles.p50, 'P50', t.muted, 'dotted'), line(r.percentiles.p95, 'P95', t.muted, 'dotted'),
    ].filter((l) => inside(l.xAxis)).concat([
      line(r.current_value, 'Your DCF', t.accent, 'solid', { text: `DCF ${fmtUsd(r.current_value, 0)}`, dy: 0 }),
      ...(r.price != null && inside(r.price) ? [line(r.price, 'Price', t.text, 'solid', { text: `Price ${fmtUsd(r.price, 0)}`, dy: 14 })] : []),
    ])
    return {
      animation: false,
      grid: { left: 40, right: 16, top: 30, bottom: 28 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (p: { dataIndex: number }[]) => {
        const i = p[0].dataIndex
        return `${fmtUsd(edges[i], 0)} – ${fmtUsd(edges[i + 1], 0)}<br/>${((counts[i] / r.n) * 100).toFixed(1)}% of draws`
      } },
      xAxis: [{ type: 'category', data: mid.map((m) => Math.round(m)), axisLabel: { color: t.muted, formatter: (v: string) => `$${v}` }, axisLine: { lineStyle: { color: t.border } }, axisTick: { show: false } }, { type: 'value', min: lo, max: hi, show: false }],
      yAxis: { type: 'value', axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false }, splitLine: { show: false } },
      series: [{ type: 'line', xAxisIndex: 1, data: [], silent: true, markLine: { symbol: 'none', silent: true, animation: false, data: lines } }, {
        type: 'bar', barCategoryGap: '8%', silent: false,
        data: counts.map((c, i) => ({ value: c, itemStyle: { color: r.price != null && mid[i] < r.price ? t.over : t.accent, opacity: 0.75 } })),
      }],
    }
  }, [t, r])
  const ref = useEChart(option)
  return (
    <Card>
      <CardTitle>Histogram <Sub>{r.n.toLocaleString()} draws · bars below the price in orange · dotted P5 / P50 / P95{r.price != null && r.price > r.histogram.edges[r.histogram.edges.length - 1] ? ` · price ${fmtUsd(r.price, 0)} lies beyond the right edge (P99)` : ''}</Sub></CardTitle>
      <div ref={ref} className="h-[280px] w-full" role="img" aria-label="Histogram of simulated value per share with price and DCF value marked" />
    </Card>
  )
}

function Tornado({ r }: { r: MCResult }) {
  const t = useChartTheme()
  const option = useMemo(() => {
    const c = r.current_value
    const rows = r.tornado.map((x) => {
      const a = Math.min(x.low_value, x.high_value), b = Math.max(x.low_value, x.high_value), m = Math.min(b, Math.max(a, c))
      return { ...x, a, b, left: m - a, right: b - m }
    })
    const lo = Math.min(c, ...rows.map((x) => x.a)), hi = Math.max(c, ...rows.map((x) => x.b))
    const pad = (hi - lo) * 0.08
    const unit = (n: string) => MC_VARS[n as MCVarName]?.unit ?? 'pct'
    return {
      animation: false,
      grid: { left: 200, right: 24, top: 24, bottom: 24 },
      tooltip: { trigger: 'item', formatter: (p: { dataIndex: number }) => {
        const x = rows[p.dataIndex], u = unit(x.variable)
        return `<strong>${humanise(x.variable)}</strong><br/>${fmtU(x.low_input, u)} → ${fmtUsd(x.low_value)}<br/>${fmtU(x.high_input, u)} → ${fmtUsd(x.high_value)}<br/>${(x.variance_share * 100).toFixed(0)}% of variance`
      } },
      xAxis: { type: 'value', min: Math.floor(lo - pad), max: Math.ceil(hi + pad), axisLabel: { color: t.muted, formatter: '${value}' }, splitLine: { lineStyle: { color: t.border, opacity: 0.5 } } },
      yAxis: { type: 'category', inverse: true, data: rows.map((x) => `${humanise(x.variable)} · ${(x.variance_share * 100).toFixed(0)}%`), axisLabel: { color: t.text, width: 190, overflow: 'truncate' }, axisLine: { lineStyle: { color: t.border } }, axisTick: { show: false } },
      series: [
        { type: 'bar', stack: 's', silent: true, itemStyle: { color: 'transparent' }, data: rows.map((x) => x.a) },
        { type: 'bar', stack: 's', barWidth: 16, itemStyle: { color: t["chart-line"], opacity: 0.8 }, data: rows.map((x) => x.left) },
        { type: 'bar', stack: 's', barWidth: 16, itemStyle: { color: t.accent, opacity: 0.8 }, data: rows.map((x) => x.right),
          markLine: { symbol: 'none', silent: true, animation: false, data: [{ xAxis: c, label: { formatter: `DCF ${fmtUsd(c, 0)}`, color: t.accent, fontSize: 11, position: 'start' }, lineStyle: { color: t.accent, type: 'solid' } }] } },
      ],
    }
  }, [t, r])
  const ref = useEChart(option)
  return (
    <Card>
      <CardTitle>Tornado <Sub>value swing per input: grey bar = input low, teal bar = input high, at ±1 sd (or low/high), others at centre · % = share of variance</Sub></CardTitle>
      <div ref={ref} className="h-[280px] w-full" role="img" aria-label="Tornado chart of value sensitivity per input" />
    </Card>
  )
}

function Breakeven({ r }: { r: MCResult }) {
  if (!r.breakeven) return null
  const rows = Object.entries(r.breakeven) as [MCVarName, ReverseSolve][]
  return (
    <Card>
      <CardTitle>How wrong can I be? <Sub>what the market price implies, one assumption at a time</Sub></CardTitle>
      <ul className="m-0 grid list-disc gap-1 pl-5">
        {rows.map(([k, s]) => {
          const m = MC_VARS[k], u = m.unit
          return <li key={k}>{s.solved && s.implied != null
            ? <>Price implies {m.phrase} of <strong>{fmtU(s.implied, u)}</strong> <Sub>(yours {fmtU(s.current, u)})</Sub></>
            : <>{m.label}: no solution <Sub>(yours {fmtU(s.current, u)}){s.reason ? ` - ${s.reason}` : ''}</Sub></>}</li>
        })}
      </ul>
    </Card>
  )
}

export function MonteCarloTab({ ticker, model = 'fcff' }: { ticker: string; model?: Model }) {
  const fcff = useAssumptions((s) => s.assumptions), ri = useRI((s) => s.assumptions)
  const a = model === 'ri' ? ri : fcff
  const mc = useMC()
  // first open for this ticker: fetch defaults, then run once
  useEffect(() => {
    if (!a || useMC.getState().ticker === ticker) return
    useMC.getState().start(ticker)
    void mcRun(ticker, model)
  }, [ticker, a, model])

  const key = mcKey(a, mc.config, mc.n, mc.seed)
  const stale = mc.result != null && isStale(mc.ranKey, key)
  const edited = isEdited(mc.config, mc.defaults)
  const recentre = edited && mc.defaultsKey !== JSON.stringify(a)
  const setCfg = (c: MCConfig) => mc.patch({ config: c })
  const r = mc.result
  return (
    <Split>
      <Card as="aside" aria-label="Distributions" className="sticky top-2 max-h-[calc(100vh-16px)] overflow-y-auto p-3.5 max-[1099px]:static max-[1099px]:max-h-none">
        <div className="mb-2.5 flex flex-wrap gap-2">
          <Button variant="default" onClick={() => void mcRun(ticker, model)} disabled={mc.busy || !a}>
            {mc.busy && <LoaderCircle className="animate-spin motion-reduce:animate-none" aria-hidden="true" />}Run simulation
          </Button>
          <Button disabled={mc.busy || !a} onClick={() => a && void mcReset(ticker, a, model)}>Reset distributions</Button>
        </div>
        <div className="mb-2 flex gap-3 text-[.88rem]">
          <label className="flex items-center gap-1.5">Draws <Input className="w-24 text-right tabular-nums" type="number" min={500} max={50000} step={500} value={mc.n} onChange={(e) => mc.patch({ n: Math.min(50000, Math.max(500, Math.round(+e.target.value) || 500)) })} /></label>
          <label className="flex items-center gap-1.5">Seed <Input className="w-24 text-right tabular-nums" type="number" step={1} value={mc.seed} onChange={(e) => mc.patch({ seed: Math.round(+e.target.value) || 0 })} /></label>
        </div>
        {mc.config && <>
          {mc.config.variables.map((v) => <VarRow key={v.name} v={v} onChange={(nv) => setCfg(patchVar(mc.config!, v.name, nv))} />)}
          <CorrEditor cfg={mc.config} onChange={setCfg} />
        </>}
        {!mc.config && <Sub className="flex items-center gap-2"><LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />Loading default distributions…</Sub>}
      </Card>
      <ResultsCol stale={mc.busy}>
        {mc.error && <Alert variant="critical" role="alert">Simulation failed: {mc.error}{r ? '. Showing the last successful run.' : ''}</Alert>}
        {stale && !mc.busy && <Alert variant="warn" role="status">
          Results are stale: {mc.ranKey && JSON.stringify(JSON.parse(mc.ranKey)[0]) !== JSON.stringify(a) ? 'the assumptions' : 'the distributions'} changed since the last run. Press <strong>Run simulation</strong> to update.
          {recentre && ' Your edited distributions stay centred on the earlier assumptions; use Reset distributions to re-centre them.'}
        </Alert>}
        {!r && !mc.error && <Loading skeleton="tab">Running simulation…</Loading>}
        {r && <>
          <Headline r={r} />
          <Histogram r={r} />
          <div className="grid grid-cols-1 items-start gap-3.5 min-[1100px]:grid-cols-[minmax(0,300px)_minmax(0,1fr)]">
            <PercentileTable r={r} />
            <Tornado r={r} />
          </div>
          <Breakeven r={r} />
          {(r.warnings.length > 0) && <ul className="list-disc pl-5 text-[.85rem] text-warn">{r.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>}
          <p className="m-0 text-[.85em] text-muted-foreground">
            Median terminal value share {fmtPct(r.median_tv_share, 0)} · {fmtPct(r.rejection_rate, 1)} of draws rejected as infeasible.
            The spread reflects the uncertainty you entered, not the market&apos;s.
          </p>
        </>}
      </ResultsCol>
    </Split>
  )
}
