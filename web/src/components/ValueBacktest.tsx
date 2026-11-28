import { useMemo, useRef, useState } from 'react'
import type { ValueBacktest as Backtest } from '../api/types'
import { backtestHeatmapOption, backtestWalkOption } from '../charts/backtestOptions'
import { fmtPct, fmtSignedPct } from '../format'
import { useValueBacktest } from '../hooks'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { Card, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'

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
  return (
    <div className="mt-2 flex flex-col gap-3">
      <p className="text-sm">
        Buy {fmtPct(sel.buy_below, 0)} below value, sell {fmtPct(sel.sell_above, 0)} above: <b>{fmtSignedPct(sel.total_return, 0)}</b> ({fmtSignedPct(sel.annualised, 1)}/yr, {sel.trades.length} trades,
        invested {fmtPct(sel.pct_invested, 0)} of the time, max drawdown {fmtSignedPct(sel.max_drawdown, 0)}{sel.trades.some((x) => x.open) && '; the last position is still open, marked to the latest price'}) against buy-and-hold <b>{fmtSignedPct(bench.total_return, 0)}</b> ({fmtSignedPct(bench.annualised, 1)}/yr, max drawdown {fmtSignedPct(bench.max_drawdown, 0)}).
      </p>
      <p className="text-[.78rem] text-muted-foreground">Cells show return minus buy-and-hold; click one to see its trades.</p>
      <div ref={heatBox} role="img" aria-label="Backtest return against buy-and-hold for each buy and sell threshold" style={{ height: compact ? 200 : 240 }} />
      <div ref={walkBox} role="img" aria-label="Price, Mosa value and the selected strategy's buys and sells" style={{ height: compact ? 220 : 260 }} />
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
      {open && q.isPending && <Skeleton className="mt-2 h-40 w-full" />}
      {open && q.isError && <p className="mt-2 text-sm text-muted-foreground">The backtest could not be loaded for {ticker}.</p>}
      {open && r && !(r.selected && r.benchmark) && <p className="mt-2 text-sm text-muted-foreground">No backtest for {ticker}: {r.reason ?? 'no value history'}.</p>}
      {open && r?.selected && r.benchmark && <Body r={r} onPick={(b, s) => setPair([b, s])} />}
    </Card>
  )
}
