import { useMemo, useRef, useState } from 'react'
import type { PortfolioParams } from '../api/client'
import type { Optimised, PortfolioBacktest as PB } from '../api/types'
import { equityOption, optimiseHeatmapOption } from '../charts/portfolioOptions'
import { fmtPct, fmtSignedPct } from '../format'
import { useOptimised, usePortfolioBacktest } from '../hooks'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'

type H = PB['horizons'][number]
const num = (e: { currentTarget: HTMLInputElement }) => e.currentTarget.valueAsNumber
const pctBox = (v: number) => Math.round(v * 1000) / 10

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="flex items-center gap-2 text-sm">{label}{children}</label>
}

function Controls({ p, onChange }: { p: PortfolioParams; onChange: (p: PortfolioParams) => void }) {
  const [text, setText] = useState(p.tickers)
  const set = (patch: Partial<PortfolioParams>) => onChange({ ...p, ...patch })
  return (
    <div className="flex flex-col gap-3">
      <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); set({ tickers: text.toUpperCase() }) }}>
        <Input aria-label="Tickers" className="max-w-sm" placeholder="Leave empty for the whole market, or type tickers: AAPL, KO, XOM" value={text} onChange={(e) => setText(e.currentTarget.value)} />
        <Button type="submit" size="sm">{text.trim() ? 'Run on these' : 'Run on the market'}</Button>
      </form>
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        <Field label="Buy when at least"><Input type="number" min={0} max={100} step={5} className="w-20" value={pctBox(p.buy)} onChange={(e) => { const v = num(e); if (Number.isFinite(v)) set({ buy: Math.min(1, Math.max(0, v / 100)) }) }} />% below value</Field>
        <Field label="sell when at least"><Input type="number" min={0} max={100} step={5} className="w-20" value={pctBox(p.sell)} onChange={(e) => { const v = num(e); if (Number.isFinite(v)) set({ sell: Math.min(1, Math.max(0, v / 100)) }) }} />% above</Field>
        <Field label="Hold at most"><Input type="number" min={1} max={50} className="w-20" value={p.slots} onChange={(e) => { const v = num(e); if (Number.isFinite(v)) set({ slots: Math.min(50, Math.max(1, Math.round(v))) }) }} />stocks</Field>
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        <Field label="When more are cheap than I have room for, prefer">
          <select aria-label="Ranking" className="rounded-md border bg-background px-2 py-1" value={p.conviction} onChange={(e) => set({ conviction: Number(e.currentTarget.value) })}>
            <option value={0}>the deepest discount</option>
            <option value={1}>deepest discount and a safe bear case</option>
            <option value={3}>mostly a safe bear case (even the pessimistic value is above the price)</option>
          </select>
        </Field>
        <Field label="At most"><Input type="number" min={1} max={50} className="w-20" placeholder="any" value={p.sectorCap ?? ''} onChange={(e) => { const v = num(e); set({ sectorCap: Number.isFinite(v) && v >= 1 ? Math.round(v) : null }) }} />per sector</Field>
      </div>
    </div>
  )
}

function HorizonTable({ hs, sel, onSel }: { hs: H[]; sel: number; onSel: (y: number) => void }) {
  return (
    <table className="w-full max-w-3xl text-sm tabular-nums">
      <thead><tr className="text-left text-muted-foreground">{['Period', 'This rule', 'Per year', 'Holding the same companies', 'Per year', 'Worst drop', 'Trades', 'In stocks'].map((h) => <th key={h} className="py-1 pr-3 font-normal">{h}</th>)}</tr></thead>
      <tbody>
        {hs.map((h) => {
          const y = (h.portfolio.equity.length ? (new Date(h.portfolio.equity.at(-1)![0]).getTime() - new Date(h.start).getTime()) / 3.156e10 : 0)
          const short = y < h.years - 0.3
          return (
            <tr key={h.years} className={`cursor-pointer border-t ${sel === h.years ? 'bg-muted/50' : ''}`} onClick={() => onSel(h.years)} aria-selected={sel === h.years}>
              <td className="py-1 pr-3"><button className="underline-offset-2 hover:underline" onClick={() => onSel(h.years)}>{h.years} years</button>{short && <span className="block text-[.72rem] text-muted-foreground">only {y.toFixed(1)}y of data</span>}</td>
              <td className="pr-3 font-medium">{fmtSignedPct(h.portfolio.total_return, 0)}</td><td className="pr-3">{fmtSignedPct(h.portfolio.annualised, 1)}</td>
              <td className="pr-3">{fmtSignedPct(h.benchmark.total_return, 0)}</td><td className="pr-3">{fmtSignedPct(h.benchmark.annualised, 1)}</td>
              <td className="pr-3">{fmtSignedPct(h.portfolio.max_drawdown, 0)}</td><td className="pr-3">{h.portfolio.trades.length}</td><td>{fmtPct(h.portfolio.pct_invested, 0)}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function Curve({ h }: { h: H }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const opt = useMemo(() => equityOption({ t, portfolio: h.portfolio, benchmark: h.benchmark, compact }), [t, h, compact])
  useEChart(opt, undefined, box)
  return <div ref={box} role="img" aria-label={`Growth over ${h.years} years: the rule against holding the same companies`} style={{ height: compact ? 220 : 280 }} />
}

function Trades({ h }: { h: H }) {
  const rows = [...h.portfolio.trades].sort((a, b) => (b.buy_date < a.buy_date ? -1 : 1)).slice(0, 60)
  if (!rows.length) return <p className="text-sm text-muted-foreground">No trades: nothing was cheap enough in this period.</p>
  return (
    <table className="w-full max-w-2xl text-sm tabular-nums">
      <thead><tr className="text-left text-muted-foreground"><th className="py-1 font-normal">Stock</th><th className="font-normal">Bought</th><th className="font-normal">Sold</th><th className="font-normal">Result</th></tr></thead>
      <tbody>{rows.map((x) => <tr key={x.ticker + x.buy_date} className="border-t"><td className="py-1"><a className="text-primary underline underline-offset-2" href={`/c/${x.ticker}`}>{x.ticker}</a></td><td>{x.buy_date} at {x.buy_price.toFixed(2)}</td><td>{x.open ? 'still held' : `${x.sell_date} at ${x.sell_price!.toFixed(2)}`}</td><td>{x.open ? '' : fmtSignedPct(x.sell_price! / x.buy_price - 1, 0)}</td></tr>)}</tbody>
    </table>
  )
}

function OptimiseBody({ o }: { o: Optimised }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const opt = useMemo(() => optimiseHeatmapOption({ t, o, compact }), [t, o, compact])
  useEChart(opt, undefined, box)
  const tb = o.train_best, te = o.test
  const beat = te.portfolio.total_return - te.benchmark.total_return
  return (
    <div className="mt-2 flex flex-col gap-3">
      <p className="text-sm">
        On the whole {o.years}-year window the best rule was to buy <b>{fmtPct(o.best.buy_below, 0)}</b> below and sell <b>{fmtPct(o.best.sell_above, 0)}</b> above: <b>{fmtSignedPct(o.best.total_return, 0)}</b> against {fmtSignedPct(o.benchmark_return, 0)} for holding. That number is flattering, because the rule was picked after seeing the answer.
      </p>
      <p className="text-sm">
        The honest test: picking the best rule using only the first 60% (to {o.split}) gives buy <b>{fmtPct(tb.buy_below, 0)}</b> below, sell <b>{fmtPct(tb.sell_above, 0)}</b> above. Run on the remaining period it returned <b>{fmtSignedPct(te.portfolio.total_return, 0)}</b> against {fmtSignedPct(te.benchmark.total_return, 0)} for holding, so it {beat >= 0 ? 'beat' : 'trailed'} holding by {Math.abs(beat * 100).toFixed(0)} points.
      </p>
      <div ref={box} role="img" aria-label="Return for each buy and sell threshold over the whole window" style={{ height: compact ? 200 : 240 }} />
      <p className="text-[.78rem] text-muted-foreground">Each square is one rule, with its return over the whole window. Blue = beat holding, orange = trailed.</p>
    </div>
  )
}

export function PortfolioBacktest() {
  const [p, setP] = useState<PortfolioParams>({ tickers: '', slots: 10, buy: 0.2, sell: 0.2, conviction: 0, sectorCap: null })
  const [years, setYears] = useState(5)
  const [opt, setOpt] = useState(false)
  const q = usePortfolioBacktest(p)
  const o = useOptimised(p, years, opt)
  const r = q.data
  const h = r?.horizons.find((x) => x.years === years) ?? r?.horizons.at(-1)
  const total = r ? r.used.length + r.pending.length + Object.keys(r.skipped).length : 0
  return (
    <div className="flex flex-col gap-3.5">
      <Card>
        <CardTitle>What would a portfolio of cheap stocks have returned?</CardTitle>
        <p className="mb-3 mt-1 text-sm text-muted-foreground">Hold only stocks priced well below Mosa's value, sell when they are well above, and compare with simply holding the same companies. Only companies Mosa can value reliably are included.</p>
        <Controls p={p} onChange={(n) => { setP(n); setOpt(false) }} />
      </Card>
      {q.isPending && <Skeleton className="h-48 w-full" />}
      {q.isError && <p className="text-sm text-muted-foreground">The backtest could not be loaded. Is the API running?</p>}
      {r && r.pending.length > 0 && (
        <p className="rounded-md border px-3 py-2 text-sm" role="status">Preparing company histories: {r.used.length + Object.keys(r.skipped).length} of {total} ready. The first run builds 10 years of values for each company and takes a few minutes; results below use what is ready and update on their own.</p>
      )}
      {r && r.horizons.length === 0 && r.pending.length === 0 && <p className="text-sm text-muted-foreground">Nothing to test: {Object.keys(r.skipped).length ? 'none of these companies has a value history (' + Object.values(r.skipped)[0] + ').' : 'no companies selected.'}</p>}
      {r && r.horizons.length > 0 && h && (
        <>
          <Card>
            <CardTitle>Results <span className="font-normal text-muted-foreground">{r.used.length} companies</span></CardTitle>
            <div className="mt-2 overflow-x-auto"><HorizonTable hs={r.horizons} sel={h.years} onSel={(y) => { setYears(y); setOpt(false) }} /></div>
            <p className="mt-2 text-[.78rem] text-muted-foreground">Click a period to see it below. "Holding the same companies" is an equal-weight basket of the same stocks, the fair thing to beat.</p>
          </Card>
          <Card>
            <CardTitle>Growth over {h.years} years</CardTitle>
            <Curve h={h} />
          </Card>
          <Card>
            <div className="flex items-start justify-between gap-2">
              <CardTitle>Find the best thresholds for {h.years} years</CardTitle>
              <Button variant="outline" size="sm" onClick={() => setOpt((x) => !x)}>{opt ? 'Hide' : 'Search'}</Button>
            </div>
            {opt && o.isFetching && <Skeleton className="mt-2 h-40 w-full" />}
            {opt && o.data === null && <p className="mt-2 text-sm text-muted-foreground">Not enough data for a search.</p>}
            {opt && o.data && !o.isFetching && <OptimiseBody o={o.data} />}
          </Card>
          <Card>
            <CardTitle>Trades in the {h.years}-year run <span className="font-normal text-muted-foreground">{h.portfolio.trades.length}</span></CardTitle>
            <div className="mt-2 overflow-x-auto"><Trades h={h} /></div>
          </Card>
          {Object.keys(r.skipped).length > 0 && (
            <details className="text-sm text-muted-foreground"><summary className="cursor-pointer">{Object.keys(r.skipped).length} companies left out</summary>
              <ul className="mt-1">{Object.entries(r.skipped).map(([t, why]) => <li key={t}>{t}: {why}</li>)}</ul>
            </details>
          )}
          <p className="text-[.78rem] text-muted-foreground">{r.method}</p>
        </>
      )}
    </div>
  )
}
