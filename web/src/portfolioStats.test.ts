import { describe, expect, it } from 'vitest'
import { breakdown, tradeRows } from './portfolioStats'

const t = (ticker: string, buy: string, bp: number, sell: string | null, sp: number | null, mark: number | null = null) => ({ ticker, buy_date: buy, buy_price: bp, sell_date: sell, sell_price: sp, open: sell === null, mark, delisted: false })
const trades = [t('A', '2024-01-01', 100, '2024-01-31', 120), t('B', '2024-02-01', 50, '2024-03-02', 40), t('A', '2024-04-01', 100, null, null, 110)]
const sectors = { A: 'Tech', B: 'Energy' }

describe('trade rows', () => {
  it('computes return and days held, marking an open trade to the last price and date', () => {
    const rows = tradeRows(trades, sectors, '2024-04-11')
    expect(rows.map((r) => [r.ticker, Math.round((r.ret ?? 0) * 100), r.days, r.open])).toEqual([['A', 20, 30, false], ['B', -20, 30, false], ['A', 10, 10, true]])
    expect(rows[1].sector).toBe('Energy')
  })
  it('an open trade with no known price has no return and is left out of the stats', () => {
    const rows = tradeRows([{ ...trades[2], mark: null }], sectors, '2024-04-11')
    expect(rows[0].ret).toBeNull()
    expect(breakdown(rows).n).toBe(0)
  })
})

describe('breakdown', () => {
  const rows = tradeRows(trades, sectors, '2024-04-11')
  it('summarises wins, losses and holding time', () => {
    const b = breakdown(rows)
    expect(b.n).toBe(3)
    expect(b.winRate).toBeCloseTo(2 / 3)
    expect(b.avgGain).toBeCloseTo(0.15)
    expect(b.avgLoss).toBeCloseTo(-0.2)
    expect(b.avgDays).toBeCloseTo(70 / 3)
    expect(b.best?.ticker).toBe('A')
    expect(b.worst?.ticker).toBe('B')
  })
  it('groups by stock and by sector, biggest total first', () => {
    const b = breakdown(rows)
    expect(b.byStock.map((s) => [s.key, s.trades, Math.round(s.total * 100)])).toEqual([['A', 2, 30], ['B', 1, -20]])
    expect(b.bySector.map((s) => s.key)).toEqual(['Tech', 'Energy'])
  })
  it('handles no trades', () => {
    const b = breakdown([])
    expect(b.n).toBe(0)
    expect(b.winRate).toBeNull()
  })
})
