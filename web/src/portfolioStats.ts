// Per-trade numbers and groupings for the backtest's trade breakdown. Pure.
import type { PortfolioBacktest } from './api/types'

type Trade = PortfolioBacktest['horizons'][number]['portfolio']['trades'][number]
export interface TradeRow { ticker: string; sector: string; buy: string; sell: string | null; buyPrice: number; sellPrice: number | null; ret: number | null; days: number; open: boolean }
export interface Group { key: string; trades: number; total: number; avg: number }

const DAY = 864e5
const days = (a: string, b: string) => Math.max(0, Math.round((Date.parse(b) - Date.parse(a)) / DAY))

/** An open trade is marked to its latest close (`mark`) on `lastDate`; with no mark it has no return yet. */
export function tradeRows(trades: Trade[], sectors: Record<string, string>, lastDate: string): TradeRow[] {
  return trades.map((x) => {
    const sellPrice = x.open ? x.mark : x.sell_price
    return { ticker: x.ticker, sector: sectors[x.ticker] ?? 'Unknown', buy: x.buy_date, sell: x.sell_date, buyPrice: x.buy_price, sellPrice, open: x.open,
      ret: sellPrice == null ? null : sellPrice / x.buy_price - 1, days: days(x.buy_date, x.sell_date ?? lastDate) }
  })
}

const group = (rows: (TradeRow & { ret: number })[], by: (r: TradeRow) => string): Group[] => {
  const m = new Map<string, number[]>()
  for (const r of rows) m.set(by(r), [...(m.get(by(r)) ?? []), r.ret])
  return [...m].map(([key, v]) => ({ key, trades: v.length, total: v.reduce((a, b) => a + b, 0), avg: v.reduce((a, b) => a + b, 0) / v.length })).sort((a, b) => b.total - a.total)
}

export function breakdown(all: TradeRow[]) {
  const rows = all.filter((r): r is TradeRow & { ret: number } => r.ret != null)
  const wins = rows.filter((r) => r.ret > 0), losses = rows.filter((r) => r.ret <= 0)
  const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null)
  const sorted = [...rows].sort((a, b) => b.ret - a.ret)
  return {
    n: rows.length, winRate: rows.length ? wins.length / rows.length : null, avgGain: mean(wins.map((r) => r.ret)), avgLoss: mean(losses.map((r) => r.ret)),
    avgDays: mean(rows.map((r) => r.days)), best: sorted[0] ?? null, worst: sorted.at(-1) ?? null,
    byStock: group(rows, (r) => r.ticker), bySector: group(rows, (r) => r.sector),
  }
}
