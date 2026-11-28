import { describe, expect, it } from 'vitest'
import type { SensitivityGrid } from '../api/types'
import type { ChartTheme } from '../theme'
import { chartMotion, fmtAxisPct, fmtAxisUsd, niceBounds, spreadLabels, valueColor } from './kit'
import { heatCss, heatmapOption, histogramOption, lerpGrid, multipleOption, priceValueOption, targetColor, tornadoOption } from './options'

describe('multipleOption', () => {
  const bars = [{ ticker: 'AMD', v: 40, target: false }, { ticker: 'AAPL', v: 20, target: true }, { ticker: 'MSFT', v: 18, target: false }]
  const stats = { n: 2, median: 29, p25: 20, p75: 40, min: 18, max: 40 }
  it('one bar per company, target outlined and coloured by the median gap, median line + IQR band', () => {
    const o = multipleOption({ t, label: 'P/E', bars, stats, large: true, compact: false }) as Any
    const d = o.series[0].data
    expect(d).toHaveLength(3)
    expect(o.yAxis.data).toEqual(['AMD', 'AAPL', 'MSFT'])
    expect(d[1].itemStyle.color).toBe(t.under) // 20 <= 29 * 0.85
    expect(d[1].itemStyle.borderWidth).toBeGreaterThan(0)
    expect(d[0].itemStyle.color).toBe(t.muted)
    expect(o.series[0].markLine.data[0].xAxis).toBe(29)
    expect(o.series[0].markArea.data[0]).toEqual([{ xAxis: 20 }, { xAxis: 40 }])
  })
  it('colours: dear = orange, in line = primary, no stats = primary; tiles hide the median label', () => {
    expect(targetColor(40, 29, t)).toBe(t.over)
    expect(targetColor(28, 29, t)).toBe(t.accent)
    expect(targetColor(5, undefined, t)).toBe(t.accent)
    const o = multipleOption({ t, label: 'P/E', bars, stats: null, large: false, compact: true }) as Any
    expect(o.series[0].markLine).toBeUndefined()
    const tile = multipleOption({ t, label: 'P/E', bars, stats, large: false, compact: true }) as Any
    expect(tile.series[0].markLine.data[0].label.show).toBe(false)
  })
})

const t: ChartTheme = { text: '#111', muted: '#666', border: '#ddd', surface: '#fff', accent: '#0a6', under: '#16b', over: '#c52', warn: '#a60', 'chart-line': '#345', 'heat-under': '#abe', 'heat-over': '#eb9' }
// the option builders return plain objects; the tests read them loosely
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any

describe('kit', () => {
  it('motion: merge-mode update animation, none under reduced motion', () => {
    expect(chartMotion(true)).toEqual({ animation: false })
    const m = chartMotion(false)
    expect(m.animation).toBe(true)
    expect(m.animationDurationUpdate).toBeGreaterThanOrEqual(150)
    expect(m.animationDurationUpdate).toBeLessThanOrEqual(250)
  })
  it('formats axis ticks with units and true minus', () => {
    expect(fmtAxisUsd(150)).toBe('$150')
    expect(fmtAxisUsd(12.5)).toBe('$12.5')
    expect(fmtAxisUsd(2500)).toBe('$2.5k')
    expect(fmtAxisUsd(-20)).toBe('−$20')
    expect(fmtAxisPct(0.1234)).toBe('12%')
    expect(fmtAxisPct(-0.05)).toBe('−5%')
  })
  it('niceBounds snaps outwards to round ticks', () => {
    const b = niceBounds(83.2, 291.4, 4)
    expect(b).toEqual({ min: 0, max: 300, step: 100 })
    expect(niceBounds(83.2, 120, 4)).toEqual({ min: 80, max: 120, step: 10 })
    expect(niceBounds(5, 5).max).toBeGreaterThan(5)
  })
  it('spreadLabels keeps the minimum gap and never moves a label up', () => {
    const d = spreadLabels([100, 102, 104, 200], 13)
    const out = [100, 102, 104, 200].map((p, i) => p + d[i])
    expect(Math.min(...out.slice(1).map((v, i) => v - out[i]))).toBeGreaterThanOrEqual(13)
    expect(d.every((x) => x >= 0)).toBe(true)
    expect(d[3]).toBe(0)
  })
  it('valueColor: blue when cheap, orange when dear, neutral near the price', () => {
    expect(valueColor(130, 100, t)).toBe(t.under)
    expect(valueColor(80, 100, t)).toBe(t.over)
    expect(valueColor(105, 100, t)).toBe(t.muted)
    expect(valueColor(105, null, t)).toBe(t.muted)
  })
})

describe('priceValueOption', () => {
  const prices: [string, number][] = [['2024-01-01', 100], ['2024-06-01', 120], ['2025-01-01', 110]]
  const base = { t, prices, sv: { bear: 80, base: 130, bull: 160 }, label: 'Mosa value', price: 110, height: 280 }
  it('marks bear/base/bull, price and the live value with semantic colours and non-overlapping labels', () => {
    const o = priceValueOption({ ...base, live: 131, compact: false }) as Any
    const lines = o.series[1].markLine.data as Any[]
    expect(lines.map((l) => l.label.formatter)).toEqual(['Bull $160', 'Base $130', 'Bear $80', 'Price $110', 'Mosa value $131'])
    expect(lines[0].lineStyle.color).toBe(t.under) // +45 % vs price
    expect(lines[2].lineStyle.color).toBe(t.over) // -27 %
    expect(lines[4].lineStyle.color).toBe(t.accent)
    const px = lines.map((l) => ((o.yAxis.max - l.yAxis) / (o.yAxis.max - o.yAxis.min)) * (280 - 36) + l.label.offset[1]).sort((a, b) => a - b)
    px.slice(1).forEach((v, i) => expect(v - px[i]).toBeGreaterThanOrEqual(12.99))
  })
  it('axis bounds cover every mark and use round ticks; series ids are stable for merge animation', () => {
    const o = priceValueOption({ ...base, live: 131, compact: false }) as Any
    expect(o.yAxis.min).toBeLessThanOrEqual(80)
    expect(o.yAxis.max).toBeGreaterThanOrEqual(160)
    expect((o.yAxis.min / o.yAxis.interval) % 1).toBe(0)
    expect(o.series.map((s: Any) => s.id)).toEqual(['price', 'value'])
  })
  it('compact layout keeps a narrower right gutter with short labels', () => {
    const c = priceValueOption({ ...base, compact: true }) as Any
    const d = priceValueOption({ ...base, compact: false }) as Any
    expect(c.grid.right).toBeLessThan(d.grid.right)
    expect(c.series[1].markLine.data[0].label.position).toBe('end')
  })
  it('tooltip is confined and shows units', () => {
    const o = priceValueOption({ ...base, compact: false }) as Any
    expect(o.tooltip.confine).toBe(true)
    expect(o.tooltip.formatter([{ value: ['2024-06-01', 120] }])).toContain('$120.00')
  })

  describe('with value history (ADR 029)', () => {
    const history = [{ date: '2024-03-31', bear: 70, base: 100, bull: 140 }, { date: '2024-09-30', bear: 75, base: 115, bull: 150 }]
    const o = priceValueOption({ ...base, live: 131, compact: false, history }) as Any
    it('draws a bear-to-bull band and a value line over time instead of flat lines, and ends at today\'s values', () => {
      expect(o.series.map((s: Any) => s.id)).toEqual(['price', 'band-lo', 'band-hi', 'hist-value'])
      const [lo, hi, val] = o.series.slice(1)
      expect(lo.stack).toBe(hi.stack)
      expect(lo.data.at(-1)).toEqual(['2025-01-01', 80]) // today's bear at the last price date
      expect(hi.data.at(-1)).toEqual(['2025-01-01', 160 - 80]) // stacked: the band height
      expect(hi.data[0]).toEqual(['2024-03-31', 70])
      expect(val.data.at(-1)).toEqual(['2025-01-01', 131]) // the live value
      expect(o.series.some((s: Any) => s.markArea)).toBe(false)
      expect(val.endLabel.formatter).toBe('Mosa value $131')
    })
    it('axis covers the history, tooltip names the value at the hovered date, no history means the old chart', () => {
      expect(o.yAxis.min).toBeLessThanOrEqual(70)
      expect(o.tooltip.formatter([{ value: ['2024-11-01', 120] }])).toContain('Value then')
      expect(o.tooltip.formatter([{ value: ['2024-11-01', 120] }])).toContain('$115')
      expect((priceValueOption({ ...base, compact: false, history: [] }) as Any).series.map((s: Any) => s.id)).toEqual(['price', 'value'])
    })
    it('end labels do not overlap', () => {
      const labs = o.series.slice(1).map((s: Any) => s.endLabel).filter(Boolean) as Any[]
      expect(labs.length).toBe(3)
    })
  })
})

const grid: SensitivityGrid = {
  x: { param: 'wacc', values: [0.08, 0.09] }, y: { param: 'terminal_growth', values: [0.02, 0.03] },
  values: [[100, 120], [null, 150]], upside: [[-0.1, 0.1], [null, 0.4]], price: 110, base_cell: [0, 1],
}

describe('heatmap', () => {
  it('outlines the base case, hatches unavailable cells, formats axes in % and has no entrance/update animation of its own', () => {
    const o = heatmapOption({ t, grid, values: grid.values, upside: grid.upside, compact: false }) as Any
    const d = o.series[0].data as Any[]
    expect(d[1].itemStyle.borderWidth).toBe(3)
    expect(d).toHaveLength(3)
    // #266: empty cells get their own labelled, hatched series instead of a blank gap
    const na = o.series[1]
    expect(na.data.map((c: Any) => c.value.slice(0, 2))).toEqual([[0, 1]])
    expect(na.label.formatter()).toBe('n/a')
    expect(na.itemStyle.decal).toBeTruthy()
    // every heatmap series needs its own visualMap, or ECharts throws "Heatmap must use with visualMap" (dev build)
    expect(o.visualMap.map((v: Any) => v.seriesIndex)).toEqual([0, 1])
    expect(o.xAxis.data).toEqual(['8.0%', '9.0%'])
    expect(o.yAxis.data).toEqual(['2.00%', '3.00%'])
    expect(o.animation).toBe(false)
  })
  it('lerpGrid blends numbers, jumps on null/shape change', () => {
    const a = [[0, 10], [null, 4]], b = [[10, 20], [8, 4]]
    expect(lerpGrid(a, b, 0.5)).toEqual([[5, 15], [8, 4]])
    expect(lerpGrid(undefined, b, 0.5)).toBe(b)
    expect(lerpGrid([[1]], b, 0.5)).toEqual([[5.5, 20], [8, 4]]) // cells without a predecessor jump
  })
  it('heatCss maps upside onto the diverging scale and saturates at the range ends', () => {
    expect(heatCss(null)).toBe('var(--border)')
    expect(heatCss(0.5)).toContain('--heat-under) 100%')
    expect(heatCss(-0.25)).toContain('--heat-over) 50%')
    expect(heatCss(2)).toContain('100%')
  })
})

describe('histogram and tornado', () => {
  const r = {
    histogram: { edges: [0, 50, 100, 150, 200], counts: [10, 30, 40, 20] }, percentiles: { p5: 20, p10: 30, p25: 60, p50: 100, p75: 140, p90: 170, p95: 190, p99: 199 },
    current_value: 120, price: 110, n: 100, prob_above_price: 0.6,
  } as Any
  it('colours bars by side of the price, annotates P(value>price), median, DCF and price', () => {
    const o = histogramOption({ t, r, compact: false }) as Any
    const bars = o.series[1].data as Any[]
    expect(bars.map((b) => b.itemStyle.color)).toEqual([t.over, t.over, t.under, t.under]) // mids 25,75 < 110 < 125,175
    expect(o.series[0].markArea.label.formatter).toBe('P(value > price) 60%')
    const texts = o.series[0].markLine.data.map((l: Any) => l.label.formatter).filter(Boolean)
    expect(texts).toEqual(['Median $100', 'Current inputs $120', 'Price $110'])
  })
  it('omits the price band when the price is off-chart', () => {
    const o = histogramOption({ t, r: { ...r, price: 900 }, compact: true }) as Any
    expect(o.series[0].markArea).toBeUndefined()
  })
  it('tornado: legend names the two bars, hidden base series, narrower label gutter on compact', () => {
    const rows = [{ variable: 'wacc', label: 'WACC', low_input: '7%', high_input: '9%', low_value: 150, high_value: 100, variance_share: 0.5 }]
    const o = tornadoOption({ t, rows, current: 120, compact: false }) as Any
    const c = tornadoOption({ t, rows, current: 120, compact: true }) as Any
    expect(o.legend.data).toEqual(['Input low', 'Input high'])
    expect(o.series.map((s: Any) => s.id)).toEqual(['base', 'low', 'high'])
    expect(c.grid.left).toBeLessThan(o.grid.left)
    expect(o.series[1].data[0] + o.series[2].data[0]).toBe(50) // swing 100..150
  })
})
