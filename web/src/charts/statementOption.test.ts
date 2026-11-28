import { describe, expect, it } from 'vitest'
import type { ChartTheme } from '../theme'
import { statementOption } from './statementOption'

const t = Object.fromEntries(['text', 'muted', 'border', 'surface', 'accent', 'under', 'over', 'warn', 'chart-line', 'heat-under', 'heat-over'].map((k) => [k, `#${k.length}${k.length}${k.length}`])) as unknown as ChartTheme
type Any = any // eslint-disable-line @typescript-eslint/no-explicit-any

describe('statementOption', () => {
  const labels = ['FY2024', 'FY2025', 'TTM']
  it('bars on the left axis, percent lines on a right axis, one series per input', () => {
    const o = statementOption({ t, labels, unit: 'B', compact: false,
      bars: [{ name: 'Revenue', data: [100, 120, null], color: '#111' }],
      lines: [{ name: 'EBIT margin', data: [30, 31.5, 32], color: '#222' }] }) as Any
    expect(o.series.map((s: Any) => [s.type, s.name])).toEqual([['bar', 'Revenue'], ['line', 'EBIT margin']])
    expect(o.series[1].yAxisIndex).toBe(1)
    expect(o.yAxis).toHaveLength(2)
    expect(o.xAxis.data).toEqual(labels)
    expect(o.series[0].data).toEqual([100, 120, null]) // a missing period stays a gap, never zero
  })
  it('median: dashed labelled reference line on the first bar series only, on the first line for line-only charts, absent when null', () => {
    const bars = [{ name: 'Revenue', data: [100, 120], color: '#111' }, { name: 'EBIT', data: [1, 2], color: '#222' }]
    const o = statementOption({ t, labels, unit: 'B', compact: false, median: 110, bars }) as Any
    expect(o.series[0].markLine.data[0].yAxis).toBe(110)
    expect(o.series[0].markLine.data[0].label.formatter).toBe('Median $110B')
    expect(o.series[1].markLine).toBeUndefined()
    const lines = [{ name: 'Net margin', data: [10, 20], color: '#333' }]
    expect((statementOption({ t, labels, unit: 'B', compact: false, lines, median: 15 }) as Any).series[0].markLine.data[0].label.formatter).toBe('Median 15%')
    expect((statementOption({ t, labels, unit: 'B', compact: false, lines, median: null }) as Any).series[0].markLine).toBeUndefined()
  })
  it('line-only charts use one axis; money and percent labels use a true minus', () => {
    const o = statementOption({ t, labels, unit: 'M', compact: true, lines: [{ name: 'Diluted shares', data: [1, 2, 3], color: '#333' }] }) as Any
    expect(o.yAxis).toHaveLength(1)
    expect(o.series[0].yAxisIndex).toBe(0)
    const f = o.tooltip.formatter([{ axisValueLabel: 'FY2025', marker: '', seriesName: 'Net', value: -5.04, seriesType: 'bar' }])
    expect(f).toContain('−$5')
  })
})
