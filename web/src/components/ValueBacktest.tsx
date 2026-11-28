import { useMemo, useRef, useState } from 'react'
import type { ValueBacktest as Backtest } from '../api/types'
import { backtestHeatmapOption, backtestWalkOption } from '../charts/backtestOptions'
import { fmtPct, fmtSignedPct } from '../format'
import { useValueBacktest } from '../hooks'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { Card, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'

const clamp = (pct: number) => Math.min(1, Math.max(0, pct / 100))

/** Percent boxes for the two thresholds; the grid and the price chart below follow whatever is typed here. */
function Controls({ pair, onChange }: { pair: [number, number]; onChange: (p: [number, number]) => void }) {
  const field = (label: string, i: 0 | 1) => (
    <label className="flex items-center gap-2 text-sm">
      {label}
      <Input type="number" min={0} max={100} step={5} className="w-20" value={Math.round(pair[i] * 1000) / 10}
        onChange={(e) => { const v = e.currentTarget.valueAsNumber; if (Number.isFinite(v)) onChange(i === 0 ? [clamp(v), pair[1]] : [pair[0], clamp(v)]) }} />%
    </label>
  )
  return <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2">{field('Buy when price is at least', 0)}<span className="text-sm text-muted-foreground self-center">below value;</span>{field('sell when at least', 1)}<span className="text-sm text-muted-foreground self-center">above</span></div>
}

const uniq = (xs: number[]) => [...new Set(xs)]

/** The charts mount only once the data is here, so useEChart finds its canvas elements on first effect. */
function Body({ r, onPick }: { r: Backtest; onPick: (buy: number, sell: number) => void }) {
  const heatBox = useRef<HTMLDivElement>(null), walkBox = useRef<HTMLDivElement>(null)
  const t = useChartTheme(heatBox)
  const compact = useCompact()
  const sel = r.selected!, bench = r.benchmark!
  const heat = useMemo(() => backtestHeatmapOption({ t, grid: r.grid, benchmark: bench, compact }), [t, r, bench, compact])
  const walk = useMemo(() => backtestWalkOption({ t, walk: r.walk, trades: sel.trades, compact }), [t, r, sel, compact])
  useEChart(heat, (p) => {
    const v = p.value as number[] | undefined
    if (v) onPick(uniq(r.grid.map((g) => g.buy_below))[v[1]], uniq(r.grid.map((g) => g.sell_above))[v[0]])
  }, heatBox)
  useEChart(walk, undefined, walkBox)
  const open = sel.trades.some((x) => x.open)
  const gap = sel.total_return - bench.total_return
  const rows: [string, string, string][] = [
    ['Total return', fmtSignedPct(sel.total_return, 0), fmtSignedPct(bench.total_return, 0)],
    ['Per year', fmtSignedPct(sel.annualised, 1), fmtSignedPct(bench.annualised, 1)],
    ['Time invested', fmtPct(sel.pct_invested, 0), '100%'],
    ['Worst drop', fmtSignedPct(sel.max_drawdown, 0), fmtSignedPct(bench.max_drawdown, 0)],
    ['Trades', String(sel.trades.length), '1 (buy on day one)'],
  ]
  return (
    <div className="mt-2 flex flex-col gap-4">
      <div>
        <p className="text-sm">
          If you had bought when the price was <b>{fmtPct(sel.buy_below, 0)} or more below</b> Mosa's value and sold when it was <b>{fmtPct(sel.sell_above, 0)} or more above</b> it, you would have {gap >= 0 ? 'beaten' : 'trailed'} simply holding by <b>{Math.abs(gap * 100).toFixed(0)} points</b>.
          {open && ' The last position is still open, valued at the latest price.'}
        </p>
        <table className="mt-2 w-full max-w-md text-sm tabular-nums">
          <thead><tr className="text-left text-muted-foreground"><th className="py-1 font-normal" /><th className="font-normal">This rule</th><th className="font-normal">Just hold</th></tr></thead>
          <tbody>{rows.map(([k, a, h]) => <tr key={k} className="border-t"><td className="py-1 text-muted-foreground">{k}</td><td>{a}</td><td>{h}</td></tr>)}</tbody>
        </table>
      </div>
      <div>
        <h4 className="text-sm font-medium">Which rule works best?</h4>
        <p className="mb-1 text-[.78rem] text-muted-foreground">Each square is one rule: down the side, how far below value to buy; across the bottom, how far above to sell. The number is its return minus just holding. Blue = it beat holding, orange = it trailed. Click a square to see that rule below.</p>
        <div ref={heatBox} role="img" aria-label="Backtest return against buy-and-hold for each buy and sell threshold" style={{ height: compact ? 200 : 240 }} />
      </div>
      <div>
        <h4 className="text-sm font-medium">What the selected rule did</h4>
        <p className="mb-1 text-[.78rem] text-muted-foreground">Black line = price, dashed green line = Mosa value (updated each quarter). ▲ = bought, ◆ = sold.</p>
        <div ref={walkBox} role="img" aria-label="Price, Mosa value and the selected strategy's buys and sells" style={{ height: compact ? 220 : 260 }} />
      </div>
      <p className="text-[.78rem] text-muted-foreground">{r.method}</p>
    </div>
  )
}

/** Opt-in (the walk loads 5 years of prices): what buying below and selling above Mosa's value would have returned, against buy-and-hold. */
export function ValueBacktest({ ticker }: { ticker: string }) {
  const [open, setOpen] = useState(false)
  const [pair, setPair] = useState<[number, number]>([0.2, 0.2])
  const q = useValueBacktest(ticker, pair[0], pair[1], open)
  const r = q.data
  return (
    <Card className="mt-3.5">
      <div className="flex items-start justify-between gap-2">
        <CardTitle>Value backtest <span className="font-normal text-muted-foreground">5y</span></CardTitle>
        <Button variant="outline" size="sm" onClick={() => setOpen((o) => !o)}>{open ? 'Hide' : 'Run backtest'}</Button>
      </div>
      {open && <Controls pair={pair} onChange={setPair} />}
      {open && q.isPending && <Skeleton className="mt-2 h-40 w-full" />}
      {open && q.isError && <p className="mt-2 text-sm text-muted-foreground">The backtest could not be loaded for {ticker}.</p>}
      {open && r && !(r.selected && r.benchmark) && <p className="mt-2 text-sm text-muted-foreground">No backtest for {ticker}: {r.reason ?? 'no value history'}.</p>}
      {open && r?.selected && r.benchmark && <Body r={r} onPick={(b, s) => setPair([b, s])} />}
    </Card>
  )
}
