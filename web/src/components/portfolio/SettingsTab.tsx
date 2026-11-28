import { useMemo, useRef, useState } from 'react'
import type { PortfolioParams } from '../../api/client'
import type { Sweep } from '../../api/types'
import { sweepHeatmapOption } from '../../charts/portfolioOptions'
import { fmtPct, fmtSignedPct } from '../../format'
import { useSweep } from '../../hooks'
import { useChartTheme, useCompact, useEChart } from '../../theme'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { SortTable, type Col } from './SortTable'

type Row = Sweep['rows'][number]
export type Applied = Pick<PortfolioParams, 'slots' | 'conviction' | 'buy' | 'sell'>
const sign = (v: number) => (v >= 0 ? 'text-undervalued' : 'text-overvalued')
const RANK: Record<number, string> = { 0: 'deepest discount', 1: 'discount + safe bear case' }
const BUYS = [0, 0.1, 0.2, 0.3]
const nearest = (xs: number[], v: number) => xs.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a))
const uniq = (xs: number[]) => [...new Set(xs)].sort((a, b) => a - b)

function Heat({ s, buy, rank, onApply }: { s: Sweep; buy: number; rank: number; onApply: (a: Applied) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const rows = useMemo(() => s.rows.filter((r) => r.buy_below === buy && r.w_conviction === rank), [s, buy, rank])
  const opt = useMemo(() => sweepHeatmapOption({ t, rows, benchmark: s.benchmark_return, compact }), [t, rows, s, compact])
  useEChart(opt, (e) => {
    const v = e.value as number[] | undefined
    if (v) onApply({ slots: uniq(rows.map((r) => r.slots))[v[1]], conviction: rank, buy, sell: uniq(rows.map((r) => r.sell_above))[v[0]] })
  }, box)
  return <div ref={box} role="img" aria-label="Return for each number of stocks held and sell threshold" style={{ height: compact ? 200 : 235 }} />
}

function Results({ s, p, onApply }: { s: Sweep; p: PortfolioParams; onApply: (a: Applied) => void }) {
  const [buy, setBuy] = useState(nearest(BUYS, p.buy)), [rank, setRank] = useState(p.conviction >= 1 ? 1 : 0)
  const [bothOnly, setBothOnly] = useState(false)
  const both = (r: Row) => r.first_return > s.benchmark_first && r.last_return > s.benchmark_last
  const bestFirst = s.rows.reduce((a, b) => (b.first_return > a.first_return ? b : a))
  const buyMatters = s.rows.some((r) => s.rows.some((q) => q.slots === r.slots && q.w_conviction === r.w_conviction && q.sell_above === r.sell_above && q.buy_below !== r.buy_below && q.total_return !== r.total_return))
  const nBoth = s.rows.filter(both).length
  const rows = bothOnly ? s.rows.filter(both) : s.rows
  const cols: Col<Row>[] = [
    { key: 'slots', label: 'Stocks held', get: (r) => r.slots, right: true },
    { key: 'rank', label: 'Prefers', get: (r) => r.w_conviction, render: (r) => RANK[r.w_conviction] },
    { key: 'buy', label: 'Buy below', get: (r) => r.buy_below, right: true, render: (r) => fmtPct(r.buy_below, 0) },
    { key: 'sell', label: 'Sell above', get: (r) => r.sell_above, right: true, render: (r) => fmtPct(r.sell_above, 0) },
    { key: 'ret', label: 'Return', get: (r) => r.total_return, right: true, render: (r) => <b className={sign(r.total_return - s.benchmark_return)}>{fmtSignedPct(r.total_return, 0)}</b> },
    { key: 'ann', label: 'Per year', get: (r) => r.annualised, right: true, render: (r) => fmtSignedPct(r.annualised, 1) },
    { key: 'first', label: 'First 60%', get: (r) => r.first_return, right: true, render: (r) => <span className={sign(r.first_return - s.benchmark_first)}>{fmtSignedPct(r.first_return, 0)}</span> },
    { key: 'last', label: 'Last 40%', get: (r) => r.last_return, right: true, render: (r) => <span className={sign(r.last_return - s.benchmark_last)}>{fmtSignedPct(r.last_return, 0)}</span> },
    { key: 'dd', label: 'Worst drop', get: (r) => r.max_drawdown, right: true, render: (r) => fmtSignedPct(r.max_drawdown, 0) },
    { key: 'n', label: 'Trades', get: (r) => r.trades, right: true },
  ]
  return (
    <div className="flex flex-col gap-4 pt-3">
      <div className="rounded-md border bg-muted/30 px-3 py-2 text-sm">
        <p>
          {s.settings_tested} settings were tried on the same data; <b>{nBoth}</b> beat holding the same companies in <b>both</b> parts of the period (first 60%, last 40%). Holding returned {fmtSignedPct(s.benchmark_first, 0)} then {fmtSignedPct(s.benchmark_last, 0)}.
        </p>
        <p className="mt-1" data-testid="chance-note">
          With {s.settings_tested} tries, about {Math.round(s.expected_both_by_chance)} would beat holding in both parts by chance alone if no setting had any edge (a coin-flip estimate; the settings overlap, so the real chance figure is lower but not zero). Beating holding in both parts is therefore weak evidence, not proof.
        </p>
        <p className="mt-1">
          Look-ahead check: the best setting in the first 60% (buy {fmtPct(bestFirst.buy_below, 0)} below, sell {fmtPct(bestFirst.sell_above, 0)} above, hold {bestFirst.slots}) returned <b className={sign(bestFirst.last_return - s.benchmark_last)}>{fmtSignedPct(bestFirst.last_return, 0)}</b> in the last 40%, against {fmtSignedPct(s.benchmark_last, 0)} for holding. The last 40% uses the same companies and the same value model, so this is not out-of-sample.
        </p>
      </div>
      {!buyMatters && (
        <p className="rounded-md border border-dashed px-3 py-2 text-sm">
          The buy level made no difference here. With this many stocks, the cheapest ones are already far below value whenever a slot opens, so a stricter buy line never excludes anyone; only the sell level and the number of stocks change the result. This usually means Mosa's value runs high for many of these companies.
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_auto]">
        <div>
          <div className="mb-1 flex flex-wrap items-center gap-2">
            <h4 className="text-sm font-medium">Return by stocks held and sell level</h4>
            <ToggleGroup type="single" value={String(buy)} onValueChange={(v) => v && setBuy(Number(v))} aria-label="Buy below">{BUYS.map((n) => <ToggleGroupItem key={n} value={String(n)}>buy {fmtPct(n, 0)} below</ToggleGroupItem>)}</ToggleGroup>
            <ToggleGroup type="single" value={String(rank)} onValueChange={(v) => v && setRank(Number(v))} aria-label="Prefers">{[0, 1].map((n) => <ToggleGroupItem key={n} value={String(n)}>{RANK[n]}</ToggleGroupItem>)}</ToggleGroup>
          </div>
          <Heat s={s} buy={buy} rank={rank} onApply={onApply} />
          <p className="text-[.74rem] text-muted-foreground">Number = return over the whole period. Blue beat holding ({fmtSignedPct(s.benchmark_return, 0)}), orange trailed it. Click a square to use it above.</p>
        </div>
      </div>
      <div>
        <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-sm font-medium">Every combination <span className="font-normal text-muted-foreground">(click a row to use it)</span></h4>
          <label className="flex items-center gap-1.5 text-[.82rem]"><input type="checkbox" checked={bothOnly} onChange={(e) => setBothOnly(e.currentTarget.checked)} />Only those that beat holding in both parts</label>
        </div>
        <SortTable rows={rows} cols={cols} init="ret" rowKey={(r) => `${r.slots}-${r.w_conviction}-${r.buy_below}-${r.sell_above}`} maxHeight={380}
          onRow={(r) => onApply({ slots: r.slots, conviction: r.w_conviction, buy: r.buy_below, sell: r.sell_above })}
          rowClass={(r) => (r.slots === p.slots && r.w_conviction === p.conviction && r.buy_below === p.buy && r.sell_above === p.sell ? 'bg-primary/10' : '')} />
      </div>
    </div>
  )
}

/** Opt-in: runs slots x ranking x thresholds (about 100 portfolio runs) for the selected period. */
export function SettingsTab({ p, years, onApply }: { p: PortfolioParams; years: number; onApply: (a: Applied) => void }) {
  const [run, setRun] = useState(false)
  const q = useSweep(p, years, run)
  if (!run) return (
    <div className="flex flex-col items-start gap-2 pt-3">
      <p className="text-sm text-muted-foreground">Try every combination of how many stocks to hold, how to rank them, and how far below value to buy and above value to sell, over the {years}-year period. Takes a few seconds.</p>
      <Button size="sm" onClick={() => setRun(true)}>Compare settings</Button>
    </div>
  )
  if (q.isFetching && !q.data) return <div className="pt-3"><Skeleton className="h-40 w-full" /><p className="mt-1 text-sm text-muted-foreground">Trying every combination…</p></div>
  if (q.isError) return <p className="pt-3 text-sm text-muted-foreground">The comparison could not be run.</p>
  if (!q.data) return <p className="pt-3 text-sm text-muted-foreground">Not enough data for a comparison in this period.</p>
  return <Results s={q.data} p={p} onApply={onApply} />
}
