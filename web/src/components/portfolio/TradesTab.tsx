import { useMemo, useRef, useState } from 'react'
import type { PortfolioBacktest } from '../../api/types'
import { stockTradesOption, tradeId } from '../../charts/portfolioOptions'
import { fmtPct, fmtSignedPct } from '../../format'
import { useTradeWalk } from '../../hooks'
import { breakdown, tradeRows, type TradeRow } from '../../portfolioStats'
import { useChartTheme, useCompact, useEChart } from '../../theme'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { SortTable, type Col } from './SortTable'

type H = PortfolioBacktest['horizons'][number]
type Pick = { kind: 'ticker' | 'sector'; key: string }
const sign = (v: number | null) => (v == null ? '' : v >= 0 ? 'text-undervalued' : 'text-overvalued')
const MAX_MINI = 8

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return <div className="rounded-md border px-2.5 py-1.5"><div className="text-[.72rem] text-muted-foreground">{label}</div><div className="text-base font-medium tabular-nums">{value}</div>{sub && <div className="text-[.7rem] text-muted-foreground">{sub}</div>}</div>
}

/** One stock's price against Mosa's value with all its trades in this run. `mini` = small-multiples size. */
function StockChart({ ticker, rows, years, end, mini }: { ticker: string; rows: TradeRow[]; years: number; end: string; mini?: boolean }) {
  const box = useRef<HTMLDivElement>(null)
  const q = useTradeWalk(ticker, years)
  const t = useChartTheme(box), compact = useCompact()
  const mine = useMemo(() => rows.filter((r) => r.ticker === ticker), [rows, ticker])
  const pts = q.data?.points
  const opt = useMemo(() => (pts?.length ? stockTradesOption({ t, walk: pts, rows: mine, end, compact, mini }) : {}), [t, pts, mine, end, compact, mini])
  useEChart(opt, undefined, box)
  const h = mini ? 170 : compact ? 260 : 320
  return (
    <div className="relative">
      <div ref={box} role="img" aria-label={`${ticker} price against Mosa's value, with its trades marked`} style={{ height: h }} />
      {!pts?.length && <p className="absolute inset-0 grid place-items-center text-sm text-muted-foreground">{q.isPending ? 'Loading…' : `No price history is loaded for ${ticker}.`}</p>}
    </div>
  )
}

function TradeLines({ rows }: { rows: TradeRow[] }) {
  return (
    <ul className="flex flex-col gap-0.5 text-[.8rem] tabular-nums">
      {[...rows].sort((a, b) => (a.buy < b.buy ? -1 : 1)).map((r) => (
        <li key={tradeId(r)} className="flex flex-wrap gap-x-2">
          <span>▲ {r.buy} @ {r.buyPrice.toFixed(2)}</span>
          <span className="text-muted-foreground">{r.open ? '… still held' : `◆ ${r.sell} @ ${r.sellPrice!.toFixed(2)}`}</span>
          <span className={sign(r.ret)}>{r.ret == null ? '' : `${fmtSignedPct(r.ret, 1)}${r.open ? ' *' : ''}`}</span>
          <span className="text-muted-foreground">{r.days} days</span>
        </li>
      ))}
    </ul>
  )
}

function Panel({ pick, rows, years, end }: { pick: Pick; rows: TradeRow[]; years: number; end: string }) {
  if (pick.kind === 'ticker') {
    const mine = rows.filter((r) => r.ticker === pick.key)
    const total = mine.reduce((a, r) => a + (r.ret ?? 0), 0)
    return (
      <div className="flex min-w-0 flex-col gap-2">
        <h4 className="text-sm font-medium"><a className="text-primary underline underline-offset-2" href={`/c/${pick.key}`}>{pick.key}</a> <span className="font-normal text-muted-foreground">{mine[0]?.sector} · {mine.length} {mine.length === 1 ? 'trade' : 'trades'} · <span className={sign(total)}>{fmtSignedPct(total, 0)}</span> summed</span></h4>
        <StockChart ticker={pick.key} rows={rows} years={years} end={end} />
        <TradeLines rows={mine} />
      </div>
    )
  }
  const tickers = [...new Set(rows.filter((r) => r.sector === pick.key).map((r) => r.ticker))]
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <h4 className="text-sm font-medium">{pick.key} <span className="font-normal text-muted-foreground">{tickers.length} {tickers.length === 1 ? 'stock' : 'stocks'} traded</span></h4>
      <div className="grid gap-3 sm:grid-cols-2">
        {tickers.slice(0, MAX_MINI).map((tk) => {
          const mine = rows.filter((r) => r.ticker === tk)
          return (
            <div key={tk} className="min-w-0 rounded-lg border p-2">
              <div className="text-[.82rem] font-medium"><a className="text-primary underline underline-offset-2" href={`/c/${tk}`}>{tk}</a> <span className="font-normal text-muted-foreground">{mine.length} {mine.length === 1 ? 'trade' : 'trades'}</span></div>
              <StockChart ticker={tk} rows={rows} years={years} end={end} mini />
              <TradeLines rows={mine} />
            </div>
          )
        })}
      </div>
      {tickers.length > MAX_MINI && <p className="text-[.78rem] text-muted-foreground">Showing {MAX_MINI} of {tickers.length}; pick a stock on the left for the rest.</p>}
    </div>
  )
}

const COLS: Col<TradeRow>[] = [
  { key: 'ticker', label: 'Stock', get: (r) => r.ticker, render: (r) => <a className="text-primary underline underline-offset-2" href={`/c/${r.ticker}`} onClick={(e) => e.stopPropagation()}>{r.ticker}</a> },
  { key: 'sector', label: 'Sector', get: (r) => r.sector },
  { key: 'buy', label: 'Bought', get: (r) => r.buy, render: (r) => <>{r.buy} <span className="text-muted-foreground">@ {r.buyPrice.toFixed(2)}</span></> },
  { key: 'sell', label: 'Sold', get: (r) => r.sell ?? '9999', render: (r) => (r.open ? <span className="text-muted-foreground">still held</span> : <>{r.sell} <span className="text-muted-foreground">@ {r.sellPrice!.toFixed(2)}</span></>) },
  { key: 'days', label: 'Days', get: (r) => r.days, right: true },
  { key: 'ret', label: 'Return', get: (r) => r.ret, right: true, render: (r) => <span className={sign(r.ret)}>{r.ret == null ? '–' : fmtSignedPct(r.ret, 1)}{r.open && r.ret != null && ' *'}</span> },
]

export function TradesTab({ h, sectors, years }: { h: H; sectors: Record<string, string>; years: number }) {
  const [by, setBy] = useState<'ticker' | 'sector'>('ticker')
  const [pick, setPick] = useState<Pick | null>(null)
  const end = h.portfolio.equity.at(-1)![0]
  const rows = useMemo(() => tradeRows(h.portfolio.trades, sectors, end), [h, sectors, end])
  const b = useMemo(() => breakdown(rows), [rows])
  if (!rows.length) return <p className="py-3 text-sm text-muted-foreground">No trades: nothing was cheap enough in this period.</p>
  const groups = by === 'ticker' ? b.byStock : b.bySector
  const cur: Pick = pick && (pick.kind === by || pick.kind === 'ticker') ? pick : { kind: by, key: groups[0].key }
  const on = (kind: Pick['kind'], key: string) => cur.kind === kind && cur.key === key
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
      <div className="grid gap-4 lg:grid-cols-[14rem_minmax(0,1fr)]">
        <div className="flex flex-col gap-2">
          <ToggleGroup type="single" value={by} onValueChange={(v) => { if (v) { setBy(v as 'ticker' | 'sector'); setPick(null) } }} aria-label="Group by"><ToggleGroupItem value="ticker" className="flex-1">Stocks</ToggleGroupItem><ToggleGroupItem value="sector" className="flex-1">Sectors</ToggleGroupItem></ToggleGroup>
          <p className="text-[.74rem] text-muted-foreground">Click one to see its price against Mosa's value with every trade marked.</p>
          <ul className="max-h-[26rem] overflow-y-auto rounded-md border text-[.82rem] tabular-nums">
            {groups.map((g) => (
              <li key={g.key}>
                <button className={`flex w-full items-center justify-between gap-2 border-b px-2 py-1.5 text-left last:border-0 hover:bg-muted/50 ${on(by, g.key) ? 'bg-primary/10 font-medium' : ''}`} aria-pressed={on(by, g.key)} onClick={() => setPick({ kind: by, key: g.key })}>
                  <span className="truncate">{g.key} <span className="text-muted-foreground">×{g.trades}</span></span>
                  <span className={sign(g.total)}>{fmtSignedPct(g.total, 0)}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <Panel pick={cur} rows={rows} years={years} end={end} />
      </div>
      <div>
        <h4 className="mb-1 text-sm font-medium">All trades <span className="font-normal text-muted-foreground">(click a heading to sort, a row to see that stock)</span></h4>
        <SortTable rows={rows} cols={COLS} init="buy" rowKey={tradeId} maxHeight={340} onRow={(r) => { setBy('ticker'); setPick({ kind: 'ticker', key: r.ticker }) }} rowClass={(r) => (cur.kind === 'ticker' && cur.key === r.ticker ? 'bg-primary/10' : '')} />
        {rows.some((r) => r.open) && <p className="mt-1 text-[.72rem] text-muted-foreground">* Still held: the rule has not sold it, because the price never reached the sell level against the value as of the last quarter-end. Shown at the latest price, which can sit above today's live Mosa value.</p>}
      </div>
    </div>
  )
}
