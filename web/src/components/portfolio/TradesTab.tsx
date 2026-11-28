import { useMemo, useRef, useState } from 'react'
import type { PortfolioBacktest } from '../../api/types'
import { tradeBarsOption } from '../../charts/portfolioOptions'
import { fmtPct, fmtSignedPct } from '../../format'
import { breakdown, tradeRows, type TradeRow } from '../../portfolioStats'
import { useChartTheme, useCompact, useEChart } from '../../theme'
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

export function TradesTab({ h, sectors }: { h: H; sectors: Record<string, string> }) {
  const box = useRef<HTMLDivElement>(null)
  const t = useChartTheme(box), compact = useCompact()
  const [by, setBy] = useState<'ticker' | 'sector'>('ticker')
  const rows = useMemo(() => tradeRows(h.portfolio.trades, sectors, h.portfolio.equity.at(-1)![0]), [h, sectors])
  const b = useMemo(() => breakdown(rows), [rows])
  const opt = useMemo(() => tradeBarsOption({ t, rows, compact }), [t, rows, compact])
  useEChart(opt, undefined, box)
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
        <h4 className="mb-1 text-sm font-medium">All trades <span className="font-normal text-muted-foreground">(click a heading to sort)</span></h4>
        <SortTable rows={rows} cols={COLS} init="buy" rowKey={(r) => r.ticker + r.buy} maxHeight={340} />
        {rows.some((r) => r.open) && <p className="mt-1 text-[.72rem] text-muted-foreground">* Still held: the rule has not sold it, because the price never reached the sell level against the value as of the last quarter-end. Shown at the latest price, which can sit above today's live Mosa value.</p>}
      </div>
    </div>
  )
}
