import { useMemo, useRef, useState } from 'react'
import type { PortfolioBacktest } from '../../api/types'
import { timelineOption, tradeBarsOption, tradeDetailOption, tradeId } from '../../charts/portfolioOptions'
import { fmtPct, fmtSignedPct } from '../../format'
import { breakdown, tradeRows, type TradeRow } from '../../portfolioStats'
import { useTradeWalk } from '../../hooks'
import { useChartTheme, useCompact, useEChart } from '../../theme'
import { Skeleton } from '@/components/ui/skeleton'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { SortTable, type Col } from './SortTable'

type H = PortfolioBacktest['horizons'][number]
const sign = (v: number | null) => (v == null ? '' : v >= 0 ? 'text-undervalued' : 'text-overvalued')

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return <div className="rounded-md border px-2.5 py-1.5"><div className="text-[.72rem] text-muted-foreground">{label}</div><div className="text-base font-medium tabular-nums">{value}</div>{sub && <div className="text-[.7rem] text-muted-foreground">{sub}</div>}</div>
}

const COLS: Col<TradeRow>[] = [
  { key: 'ticker', label: 'Stock', get: (r) => r.ticker, render: (r) => <a className="text-primary underline underline-offset-2" href={`/c/${r.ticker}`}>{r.ticker}</a> },
  { key: 'sector', label: 'Sector', get: (r) => r.sector },
  { key: 'buy', label: 'Bought', get: (r) => r.buy, render: (r) => <>{r.buy} <span className="text-muted-foreground">@ {r.buyPrice.toFixed(2)}</span></> },
  { key: 'sell', label: 'Sold', get: (r) => r.sell ?? '9999', render: (r) => (r.open ? <span className="text-muted-foreground">still held</span> : <>{r.sell} <span className="text-muted-foreground">@ {r.sellPrice!.toFixed(2)}</span></>) },
  { key: 'days', label: 'Days', get: (r) => r.days, right: true },
  { key: 'ret', label: 'Return', get: (r) => r.ret, right: true, render: (r) => <span className={sign(r.ret)}>{r.ret == null ? '–' : fmtSignedPct(r.ret, 1)}{r.open && r.ret != null && ' *'}</span> },
]

function Timeline({ rows, end, sel, onSel }: { rows: TradeRow[]; end: string; sel: string | null; onSel: (id: string) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const sorted = useMemo(() => [...rows].sort((a, b) => (a.buy < b.buy ? -1 : 1)), [rows])
  const opt = useMemo(() => timelineOption({ t, rows, end, sel, compact }), [t, rows, end, sel, compact])
  useEChart(opt, (e) => { const r = sorted[(e as { seriesIndex?: number }).seriesIndex ?? -1]; if (r) onSel(tradeId(r)) }, box)
  return <div ref={box} role="img" aria-label="Timeline of every position held, from buy to sell" style={{ height: Math.min(480, Math.max(150, rows.length * (compact ? 15 : 17) + 36)) }} />
}

function Detail({ row, rows, years, end }: { row: TradeRow; rows: TradeRow[]; years: number; end: string }) {
  const box = useRef<HTMLDivElement>(null)
  const q = useTradeWalk(row.ticker, years)
  const t = useChartTheme(box), compact = useCompact()
  const mine = useMemo(() => rows.filter((r) => r.ticker === row.ticker), [rows, row.ticker])
  const pts = q.data?.points
  const opt = useMemo(() => (pts?.length ? tradeDetailOption({ t, walk: pts, rows: mine, sel: tradeId(row), end, compact }) : {}), [t, pts, mine, row, end, compact])
  useEChart(opt, undefined, box)
  const at = pts?.find((p) => p.date >= row.buy)
  const disc = at ? row.buyPrice / at.value - 1 : null
  return (
    <div className="rounded-lg border p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h4 className="text-sm font-medium"><a className="text-primary underline underline-offset-2" href={`/c/${row.ticker}`}>{row.ticker}</a> <span className="font-normal text-muted-foreground">{row.sector}</span></h4>
        <p className="text-[.82rem] tabular-nums text-muted-foreground">
          Bought {row.buy} at {row.buyPrice.toFixed(2)}{disc != null && <> ({fmtSignedPct(disc, 0)} vs Mosa value then)</>}
          {' · '}{row.open ? 'still held' : `sold ${row.sell} at ${row.sellPrice!.toFixed(2)}`}
          {row.ret != null && <> · <b className={sign(row.ret)}>{fmtSignedPct(row.ret, 1)}</b> in {row.days} days</>}
        </p>
      </div>
      {q.isPending && <Skeleton className="mt-2 h-48 w-full" />}
      {q.data && !pts?.length && <p className="mt-2 text-sm text-muted-foreground">No price history is loaded for {row.ticker} in this period.</p>}
      <div ref={box} role="img" aria-label={`${row.ticker} price against Mosa's value with this trade marked`} style={{ height: pts?.length ? (compact ? 230 : 280) : 0 }} />
    </div>
  )
}

export function TradesTab({ h, sectors, years }: { h: H; sectors: Record<string, string>; years: number }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const [by, setBy] = useState<'ticker' | 'sector'>('ticker')
  const [picked, setPicked] = useState<string | null>(null)
  const rows = useMemo(() => tradeRows(h.portfolio.trades, sectors, h.portfolio.equity.at(-1)![0]), [h, sectors])
  const b = useMemo(() => breakdown(rows), [rows])
  const end = h.portfolio.equity.at(-1)![0]
  const opt = useMemo(() => tradeBarsOption({ t, rows, compact }), [t, rows, compact])
  useEChart(opt, undefined, box)
  const latest = useMemo(() => [...rows].sort((a, b) => (a.buy < b.buy ? 1 : -1))[0], [rows])
  const row = rows.find((r) => tradeId(r) === picked) ?? latest
  if (!rows.length) return <p className="py-3 text-sm text-muted-foreground">No trades: nothing was cheap enough in this period.</p>
  const groups = by === 'ticker' ? b.byStock : b.bySector
  return (
    <div className="flex flex-col gap-4 pt-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label="Trades" value={String(rows.length)} sub={`${rows.filter((r) => r.open).length} still open`} />
        <Stat label="Won" value={b.winRate == null ? '–' : fmtPct(b.winRate, 0)} sub="of trades made money" />
        <Stat label="Average win" value={b.avgGain == null ? '–' : fmtSignedPct(b.avgGain, 1)} />
        <Stat label="Average loss" value={b.avgLoss == null ? '–' : fmtSignedPct(b.avgLoss, 1)} />
        <Stat label="Held for" value={b.avgDays == null ? '–' : `${Math.round(b.avgDays)} days`} sub="on average" />
        <Stat label="Best / worst" value={b.best && b.worst ? `${b.best.ticker} / ${b.worst.ticker}` : '–'} sub={b.best && b.worst ? `${fmtSignedPct(b.best.ret, 0)} / ${fmtSignedPct(b.worst.ret, 0)}` : undefined} />
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_17rem]">
        <div>
          <h4 className="text-sm font-medium">Every trade, in the order bought</h4>
          <div ref={box} role="img" aria-label="Return of each trade" style={{ height: compact ? 200 : 230 }} />
        </div>
        <div>
          <div className="mb-1 flex items-center justify-between"><h4 className="text-sm font-medium">What made the money</h4>
            <ToggleGroup type="single" value={by} onValueChange={(v) => v && setBy(v as 'ticker' | 'sector')} aria-label="Group by"><ToggleGroupItem value="ticker">Stock</ToggleGroupItem><ToggleGroupItem value="sector">Sector</ToggleGroupItem></ToggleGroup></div>
          <table className="w-full text-[.82rem] tabular-nums">
            <thead><tr className="text-left text-muted-foreground"><th className="py-1 font-normal">{by === 'ticker' ? 'Stock' : 'Sector'}</th><th className="text-right font-normal">Trades</th><th className="text-right font-normal">Sum of returns</th></tr></thead>
            <tbody>{groups.slice(0, 8).map((g) => <tr key={g.key} className="border-t"><td className="py-0.5">{g.key}</td><td className="text-right">{g.trades}</td><td className={`text-right ${sign(g.total)}`}>{fmtSignedPct(g.total, 0)}</td></tr>)}</tbody>
          </table>
        </div>
      </div>
      <div>
        <h4 className="text-sm font-medium">When each position was held <span className="font-normal text-muted-foreground">(click a bar to see that trade)</span></h4>
        <Timeline rows={rows} end={end} sel={tradeId(row)} onSel={setPicked} />
      </div>
      {row && <Detail row={row} rows={rows} years={years} end={end} />}
      <div>
        <h4 className="mb-1 text-sm font-medium">All trades <span className="font-normal text-muted-foreground">(click a heading to sort, a row to see the trade)</span></h4>
        <SortTable rows={rows} cols={COLS} init="buy" rowKey={tradeId} maxHeight={340} onRow={(r) => setPicked(tradeId(r))} rowClass={(r) => (tradeId(r) === tradeId(row) ? 'bg-primary/10' : '')} />
        {rows.some((r) => r.open) && <p className="mt-1 text-[.72rem] text-muted-foreground">* Still held: the rule has not sold it, because the price never reached the sell level against the value as of the last quarter-end. Shown at the latest price, which can sit above today's live Mosa value.</p>}
      </div>
    </div>
  )
}
