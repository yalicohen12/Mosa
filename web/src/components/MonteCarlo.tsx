import { InlineDisclaimer } from './Disclaimer'
import { METHOD } from '../methodAnchors'
import { HowLink } from './HowLink'
import { Term } from './Term'
import { mcStory } from '../narrative'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { Model, MCConfig, MCResult, MCVarName, MCVariable, ReverseSolve } from '../api/types'
import { fmtPct, fmtSignedPct, fmtUsd, fmtX, upsideClass } from '../format'
import { addPair, hasPair, isEdited, isStale, mcKey, mcRun, mcResetAction, mixWeights, MC_VARS, patchVar, removePair, setRho, switchDist } from '../mc'
import { useWeights } from '../scenarioWeights'
import { useAssumptions, useMC, useRI } from '../store'
import { histogramOption, tornadoOption } from '../charts/options'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { LoaderCircle, X } from 'lucide-react'
import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Table, TableBody, TableCell, TableHead, TableRow } from '@/components/ui/table'
import { cn } from '@/lib/utils'
import { AnimatedNumber } from '../motion'
import { ChartFrame, chartHeight } from './ChartFrame'
import { AssumptionsLayout } from './AssumptionsLayout'
import type { SummaryVM } from '../summary'
import { IntInput } from './IntInput'
import { ChangeMyMind } from './ChangeMyMind'
import { Loading } from './Loading'
import { ResultsCol, Split, Sub } from './Bits'
import { ShareCard } from './ShareCard'
import { StressCard } from './StressCard'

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
        <div><Sub><Term id="p_above_price">P(value &gt; price)</Term><HowLink to={METHOD.mc} what="the probability that value exceeds price" /></Sub><strong className="!text-[2.6rem] leading-[1.1]"><AnimatedNumber value={r.prob_above_price} format={(n) => fmtPct(n, 0)} eps={5e-4} /></strong></div>
        <div><Sub><Term id="expected_return">Expected return</Term></Sub><strong className={upsideClass(r.expected_return)}><AnimatedNumber value={r.expected_return} format={fmtSignedPct} eps={5e-5} /></strong><Sub className="text-[.78rem]">mean {fmtUsd(r.mean)}</Sub></div>
        <div><Sub><Term id="percentile">Median value</Term></Sub><strong><AnimatedNumber value={med} format={fmtUsd} /></strong><Sub className="text-[.78rem]">{vs(med)} ({fmtUsd(p)})</Sub></div>
        <div><Sub><Term id="percentile">P10 downside</Term></Sub><strong><AnimatedNumber value={p10} format={fmtUsd} /></strong><Sub className="text-[.78rem]">{vs(p10)}</Sub></div>
      </div>
      {mcStory(r) && <p className="mt-3">{mcStory(r)}</p>}
      {r.mixture && <p className="mt-1.5 text-[.9rem] text-muted-foreground">Scenario mix: {(['bear', 'base', 'bull'] as const).map((k) => `${(r.mixture?.counts[k] ?? 0).toLocaleString('en-US')} ${k}`).join(', ')} draws (weights {(['bear', 'base', 'bull'] as const).map((k) => Math.round((r.mixture?.weights[k] ?? 0) * 100)).join(' / ')}).</p>}
      {r.price_percentile != null && <p className="mt-1.5">The market price sits at the <strong>{Math.round(r.price_percentile * 100)}th percentile</strong> of your distribution.</p>}
    </Card>
  )
}

function PercentileTable({ r }: { r: MCResult }) {
  const rows = [
    ...Object.entries(r.percentiles).map(([k, v]) => ({ label: k.toUpperCase(), v, kind: '' })),
    { label: 'Mean', v: r.mean, kind: 'mean' },
    ...(r.price != null ? [{ label: 'Market price', v: r.price, kind: 'mark' }] : []),
    { label: 'Value at current inputs', v: r.current_value, kind: 'mark accent' },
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
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const option = useMemo(() => histogramOption({ t, r, compact }), [t, r, compact])
  const ref = useEChart(option, undefined, box)
  const beyond = r.price != null && r.price > r.histogram.edges[r.histogram.edges.length - 1]
  return (
    <ChartFrame
      chartRef={ref} option={option} height={chartHeight(compact)} status={r.histogram.counts.some((c) => c > 0) ? 'ready' : 'empty'} message="No draws to show."
      title="Histogram" sub={`${r.n.toLocaleString()} draws · blue = value above the price, orange = below · dashed median${beyond ? ` · price ${fmtUsd(r.price, 0)} lies beyond the right edge (P99)` : ''}`}
      aria={`Histogram of ${r.n} simulated values per share: median ${fmtUsd(r.percentiles.p50, 0)}, ${fmtPct(r.prob_above_price, 0)} of draws above the price${r.price != null ? ` of ${fmtUsd(r.price, 0)}` : ''}, value at current inputs ${fmtUsd(r.current_value, 0)}`}
      summary={<>Median {fmtUsd(r.percentiles.p50, 0)}; 90% of draws between {fmtUsd(r.percentiles.p5, 0)} and {fmtUsd(r.percentiles.p95, 0)}{r.prob_above_price != null && <>; {fmtPct(r.prob_above_price, 0)} above the price</>}.</>}
      table={{
        caption: 'Simulated value per share by bin', head: ['Value per share', 'Draws', 'Share of draws'],
        rows: r.histogram.counts.map((c, i) => [`${fmtUsd(r.histogram.edges[i], 0)} – ${fmtUsd(r.histogram.edges[i + 1], 0)}`, c.toLocaleString('en-US'), fmtPct(c / r.n, 1)]),
      }}
    />
  )
}

function Tornado({ r }: { r: MCResult }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const rows = useMemo(() => r.tornado.map((x) => {
    const u = MC_VARS[x.variable as MCVarName]?.unit ?? 'pct'
    return { ...x, label: humanise(x.variable), low_input: fmtU(x.low_input, u), high_input: fmtU(x.high_input, u) }
  }), [r.tornado])
  const option = useMemo(() => tornadoOption({ t, rows, current: r.current_value, compact }), [t, rows, r.current_value, compact])
  const ref = useEChart(option, undefined, box)
  return (
    <ChartFrame
      chartRef={ref} option={option} height={chartHeight(compact)} status={rows.length ? 'ready' : 'empty'} message="No input swings to show."
      title="Tornado" sub="value swing per input at ±1 sd (or low/high), others at centre · % = share of variance"
      aria={`Tornado chart of value sensitivity per input; largest swing: ${rows[0]?.label ?? 'none'}`}
      summary={rows[0] && <>Largest swing: {rows[0].label}, {fmtUsd(Math.min(rows[0].low_value, rows[0].high_value), 0)} to {fmtUsd(Math.max(rows[0].low_value, rows[0].high_value), 0)} per share.</>}
      table={{
        caption: 'Value swing per input', head: ['Input', 'Low input', 'Value at low', 'High input', 'Value at high', 'Share of variance'],
        rows: rows.map((x) => [x.label, x.low_input, fmtUsd(x.low_value, 0), x.high_input, fmtUsd(x.high_value, 0), fmtPct(x.variance_share, 0)]),
      }}
    />
  )
}

function Breakeven({ r }: { r: MCResult }) {
  if (!r.breakeven) return null
  const rows = (Object.entries(r.breakeven) as [MCVarName, ReverseSolve][]).map(([k, s]) => ({
    key: k, label: MC_VARS[k].label, unit: MC_VARS[k].unit, implied: s.solved ? s.implied ?? null : null, current: s.current,
  }))
  if (r.price == null) return null
  return (
    <Card>
      <CardTitle>How wrong can I be? <Sub>what the market price implies, one assumption at a time</Sub></CardTitle>
      <ChangeMyMind price={r.price} rows={rows} />
    </Card>
  )
}

/** `vm`: when given, a phone gets the results first with the distributions in a bottom sheet (AssumptionsLayout). */
export function MonteCarloTab({ ticker, model = 'fcff', name, priceDate, vm }: { ticker: string; model?: Model; name?: string | null; priceDate?: string | null; vm?: SummaryVM }) {
  const fcff = useAssumptions((s) => s.assumptions), ri = useRI((s) => s.assumptions)
  const a = model === 'ri' ? ri : fcff
  const mc = useMC()
  // first open for this ticker: fetch defaults, then run once
  useEffect(() => {
    if (!a || useMC.getState().ticker === ticker) return
    useMC.getState().start(ticker)
    void mcRun(ticker, model)
  }, [ticker, a, model])

  const [weights] = useWeights(ticker)
  const mix = mixWeights(mc.mix, model, weights)
  const key = mcKey(a, mc.config, mc.n, mc.seed, mix)
  const stale = mc.result != null && isStale(mc.ranKey, key)
  const edited = isEdited(mc.config, mc.defaults)
  const recentre = edited && mc.defaultsKey !== JSON.stringify(a)
  const setCfg = (c: MCConfig) => mc.patch({ config: c })
  const r = mc.result
  const panel = (
      <Card as="aside" aria-label="Distributions" className="sticky top-[calc(var(--verdict-bar-h,0px)+8px)] max-h-[calc(100vh-16px-var(--verdict-bar-h,0px)-var(--notice-h,0px))] overflow-y-auto p-3.5 max-[1099px]:static max-[1099px]:max-h-none">
        <div className="mb-2.5 flex flex-wrap gap-2">
          <Button variant="default" onClick={() => void mcRun(ticker, model)} disabled={mc.busy || !a}>
            {mc.busy && <LoaderCircle className="animate-spin motion-reduce:animate-none" aria-hidden="true" />}Run simulation
          </Button>
          <Button disabled={mc.busy || !a} onClick={() => a && void mcResetAction(ticker, a, model)}>Reset distributions</Button>
        </div>
        <div className="mb-2 flex flex-wrap gap-3 text-[.88rem]">
          <label className="flex items-center gap-1.5">Draws <IntInput className="w-24 text-right tabular-nums" label="Draws (500 to 50,000)" min={500} max={50000} value={mc.n} onCommit={(n) => mc.patch({ n })} /></label>
          <label className="flex items-center gap-1.5">Seed <IntInput className="w-24 text-right tabular-nums" label="Seed (0 or more)" min={0} max={2 ** 32 - 1} value={mc.seed} onCommit={(seed) => mc.patch({ seed })} /></label>
          <Sub className="self-center">draws 500–50,000 · seed ≥ 0</Sub>
        </div>
        {model !== 'ri' && (
          <div className="mb-3 flex flex-col gap-1 text-[.88rem]">
            <label className="flex items-center gap-2" htmlFor="mc-mix">
              <Switch id="mc-mix" checked={mc.mix} onCheckedChange={(v) => mc.patch({ mix: v })} />Mix scenarios
            </label>
            <Sub>{mc.mix
              ? `Draws bear, base and bull by your scenario weights (${Math.round(weights.bear * 100)} / ${Math.round(weights.base * 100)} / ${Math.round(weights.bull * 100)}) around these distributions and pools them; set the weights from Scenario-weighted in the header.`
              : 'Off: every draw is centred on your current assumptions.'}</Sub>
          </div>
        )}
        {mc.config && <>
          {mc.config.variables.map((v) => <VarRow key={v.name} v={v} onChange={(nv) => setCfg(patchVar(mc.config!, v.name, nv))} />)}
          <CorrEditor cfg={mc.config} onChange={setCfg} />
        </>}
        {!mc.config && <Sub className="flex items-center gap-2"><LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />Loading default distributions…</Sub>}
      </Card>
  )
  const results = (
      <ResultsCol stale={mc.busy}>
        {mc.error && <Alert variant="critical" role="alert">Simulation failed: {mc.error}{r ? '. Showing the last successful run.' : ''}</Alert>}
        {stale && !mc.busy && <Alert variant="warn" role="status">
          Results are stale: {mc.ranKey && JSON.stringify(JSON.parse(mc.ranKey)[0]) !== JSON.stringify(a) ? 'the assumptions' : 'the distributions'} changed since the last run. Press <strong>Run simulation</strong> to update.
          {recentre && ' Your edited distributions stay centred on the earlier assumptions; use Reset distributions to re-centre them.'}
        </Alert>}
        {!r && !mc.error && <Loading skeleton="tab">Running simulation…</Loading>}
        {r && <>
          <InlineDisclaimer />
          <Headline r={r} />
          <Histogram r={r} />
          <div className="grid grid-cols-1 items-start gap-3.5 min-[1100px]:grid-cols-[minmax(0,300px)_minmax(0,1fr)]">
            <PercentileTable r={r} />
            <Tornado r={r} />
          </div>
          <Breakeven r={r} />
          {model !== 'ri' && <StressCard key={ticker} ticker={ticker} assumptions={fcff} onApply={useAssumptions.getState().applyPatch} />}
          {!stale && <ShareCard ticker={ticker} name={name} priceDate={priceDate} model={model} result={r} assumptions={a} config={mc.config} />}
          {(r.warnings.length > 0) && <ul className="list-disc pl-5 text-[.85rem] text-warn">{r.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>}
          <p className="m-0 text-[.85em] text-muted-foreground">
            Median terminal value share {fmtPct(r.median_tv_share, 0)} · {fmtPct(r.rejection_rate, 1)} of draws rejected as infeasible.
            The spread reflects the uncertainty you entered, not the market&apos;s.
          </p>
        </>}
      </ResultsCol>
  )
  return vm ? <AssumptionsLayout vm={vm} panel={panel} title="Distributions">{results}</AssumptionsLayout> : <Split>{panel}{results}</Split>
}
