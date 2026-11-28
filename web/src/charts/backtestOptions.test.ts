import { describe, expect, it } from 'vitest'
import type { ChartTheme } from '../theme'
import { backtestHeatmapOption, backtestWalkOption } from './backtestOptions'

type Any = any // eslint-disable-line
const t: ChartTheme = { text: '#111', muted: '#666', border: '#ddd', surface: '#fff', accent: '#0a6', under: '#16b', over: '#c52', warn: '#a60', 'chart-line': '#345', 'heat-under': '#abe', 'heat-over': '#eb9' }
const res = (b: number, s: number, r: number, trades: Any[] = []) => ({ buy_below: b, sell_above: s, total_return: r, annualised: 0, pct_invested: 0.5, max_drawdown: -0.1, trades })
const grid = [res(0, 0, 0.5), res(0, 0.1, 0.1), res(0.1, 0, 0.3), res(0.1, 0.1, 0.2)]

describe('backtestHeatmapOption', () => {
  it('one cell per pair, valued as return minus buy-and-hold, blue when ahead and orange when behind', () => {
    const o = backtestHeatmapOption({ t, grid, benchmark: res(0, 0, 0.25), compact: false }) as Any
    const d = o.series[0].data
    expect(d).toHaveLength(4)
    expect(d[0].value.slice(0, 3)).toEqual([0, 0, 0.25]) // x = sell index, y = buy index
    expect(d[1].value[2]).toBeCloseTo(-0.15)
    expect(o.visualMap.pieces).toEqual([{ gte: 0, color: t['heat-under'] }, { lt: 0, color: t['heat-over'] }])
  })
})

describe('backtestWalkOption', () => {
  const walk = [{ date: '2024-01-01', close: 100, value: 100 }, { date: '2024-01-02', close: 75, value: 100 }, { date: '2024-01-03', close: 125, value: 100 }]
  const trade = (sell: string | null) => ({ buy_date: '2024-01-02', buy_price: 75, sell_date: sell, sell_price: sell ? 125 : null, open: !sell })
  it('marks a buy and a sell for a closed trade', () => {
    const s = (backtestWalkOption({ t, walk, trades: [trade('2024-01-03')], compact: false }) as Any).series
    expect(s[2].data).toEqual([['2024-01-02', 75]])
    expect(s[3].data).toEqual([['2024-01-03', 125]])
    expect(s[1].step).toBe('end')
  })
  it('an open trade has a buy marker and no sell marker', () => {
    const s = (backtestWalkOption({ t, walk, trades: [trade(null)], compact: false }) as Any).series
    expect(s[2].data).toHaveLength(1)
    expect(s[3].data).toHaveLength(0)
  })
})
