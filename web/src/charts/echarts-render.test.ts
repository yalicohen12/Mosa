// Renders option builders through real ECharts (SSR, SVG renderer) so ECharts' own development checks run in CI.
// The app's chart hook is stubbed in jsdom (test/setup.ts), which is how a heatmap series without a visualMap shipped:
// ECharts' dev build throws "Heatmap must use with visualMap" and the DCF tab crashed in development.
import { HeatmapChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'
import { describe, expect, it } from 'vitest'
import sens from '../fixtures/sensitivity.json'
import type { SensitivityGrid } from '../api/types'
import { heatmapOption } from './options'
import type { ChartTheme } from '../theme'

echarts.use([HeatmapChart, GridComponent, TooltipComponent, VisualMapComponent, SVGRenderer])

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
})
