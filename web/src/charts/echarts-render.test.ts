// Renders option builders through real ECharts (SSR, SVG renderer) so ECharts' own development checks run in CI.
// The app's chart hook is stubbed in jsdom (test/setup.ts), which is how a heatmap series without a visualMap shipped:
// ECharts' dev build throws "Heatmap must use with visualMap" and the DCF tab crashed in development.
import { HeatmapChart, LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'
import { describe, expect, it } from 'vitest'
import sens from '../fixtures/sensitivity.json'
import type { SensitivityGrid } from '../api/types'
import { backtestHeatmapOption, backtestWalkOption } from './backtestOptions'
import { heatmapOption } from './options'
import { equityOption, sweepHeatmapOption, tradeBarsOption } from './portfolioOptions'
import type { ChartTheme } from '../theme'

echarts.use([HeatmapChart, LineChart, ScatterChart, GridComponent, TooltipComponent, VisualMapComponent, SVGRenderer])

const t = new Proxy({}, { get: () => '#888888' }) as ChartTheme

describe('real ECharts render', () => {
  it('heatmap with infeasible (n/a) cells renders without throwing', () => {
    const grid = sens as unknown as SensitivityGrid
    // force at least one infeasible cell so the n/a series is present
    const values = grid.values.map((row, y) => row.map((v, x) => (x === 0 && y === 0 ? null : v)))
    const chart = echarts.init(null, null, { renderer: 'svg', ssr: true, width: 600, height: 360 })
    expect(() => chart.setOption(heatmapOption({ t, grid, values, upside: grid.upside, compact: true }))).not.toThrow()
    expect(chart.renderToSVGString()).toContain('<svg')
    chart.dispose()
  })

  it('backtest heatmap and walk render through real ECharts', () => {
    const r = (b: number, s: number, ret: number) => ({ buy_below: b, sell_above: s, total_return: ret, annualised: 0, pct_invested: 0.5, max_drawdown: -0.1, trades: [] })
    const grid = [r(0, 0, 0.5), r(0, 0.1, 0.1), r(0.1, 0, 0.3), r(0.1, 0.1, 0.2)]
    const heat = echarts.init(null, null, { renderer: 'svg', ssr: true, width: 600, height: 240 })
    expect(() => heat.setOption(backtestHeatmapOption({ t, grid, benchmark: r(0, 0, 0.25), compact: false }))).not.toThrow()
    expect(heat.renderToSVGString()).toContain('<svg')
    heat.dispose()
    const walk = [{ date: '2024-01-01', close: 100, value: 100 }, { date: '2024-01-02', close: 75, value: 100 }]
    const w = echarts.init(null, null, { renderer: 'svg', ssr: true, width: 600, height: 260 })
    const trades = [{ buy_date: '2024-01-02', buy_price: 75, sell_date: null, sell_price: null, open: true }]
    expect(() => w.setOption(backtestWalkOption({ t, walk, trades, compact: false }))).not.toThrow()
    w.dispose()
  })

  it('portfolio growth lines, trade bars and the settings grid render without throwing', () => {
    const st = (eq: [string, number][]) => ({ total_return: 0, annualised: 0, max_drawdown: 0, pct_invested: 0, avg_positions: 0, equity: eq, trades: [] })
    const eq = (a: number): [string, number][] => [['2024-01-01', 1], ['2024-06-01', a], ['2025-01-01', a * 1.1]]
    const h = { years: 1, start: '2024-01-01', portfolio: st(eq(1.1)), benchmark: st(eq(0.9)), indices: { SPY: st(eq(1.05)), QQQ: st(eq(1.2)) } }
    const line = echarts.init(null, null, { renderer: 'svg', ssr: true, width: 600, height: 260 })
    expect(() => line.setOption(equityOption({ t, h, compact: false }))).not.toThrow()
    expect(line.renderToSVGString()).toContain('<svg')
    line.dispose()
    const row = (ticker: string, ret: number | null, open = false) => ({ ticker, sector: 'Tech', buy: '2024-01-01', sell: open ? null : '2024-02-01', buyPrice: 10, sellPrice: 11, ret, days: 31, open })
    const bars = echarts.init(null, null, { renderer: 'svg', ssr: true, width: 600, height: 230 })
    expect(() => bars.setOption(tradeBarsOption({ t, rows: [row('A', 0.2), row('B', -0.1), row('C', 0.05, true), row('D', null, true)], compact: false }))).not.toThrow()
    bars.dispose()
    const c = (b: number, s: number, r: number) => ({ slots: 10, w_conviction: 0, buy_below: b, sell_above: s, total_return: r, annualised: 0, max_drawdown: 0, trades: 3, first_return: 0, last_return: 0 })
    const heat = echarts.init(null, null, { renderer: 'svg', ssr: true, width: 600, height: 240 })
    expect(() => heat.setOption(sweepHeatmapOption({ t, rows: [c(0, 0, 0.5), c(0, 0.1, 0.1), c(0.1, 0, 0.3), c(0.1, 0.1, 0.2)], benchmark: 0.25, compact: false }))).not.toThrow()
    heat.dispose()
  })
})
