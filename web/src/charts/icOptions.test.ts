import { describe, expect, it } from 'vitest'
import fixture from '../fixtures/ic-backtest.json'
import * as S from '../api/gen/schemas'
import type { ChartTheme } from '../theme'
import { icSeriesOption, quantileOption } from './icOptions'

type Any = any // eslint-disable-line
const t: ChartTheme = { text: '#111', muted: '#666', border: '#ddd', surface: '#fff', accent: '#0a6', under: '#16b', over: '#c52', warn: '#a60', 'chart-line': '#345', 'heat-under': '#abe', 'heat-over': '#eb9' }

describe('signal quality fixture and charts', () => {
  it('the fixture matches the generated schema', () => {
    expect(S.IcBacktestOut.safeParse(fixture).success).toBe(true)
  })
  const h = fixture.horizons.find((x) => x.months === 12)!
  it('IC line has one point per date plus a sector-neutral line', () => {
    const o = icSeriesOption({ t, h: h as Any, compact: false }) as Any
    expect(o.series[0].data).toHaveLength(h.series.length)
    expect(o.series[0].data[0]).toEqual([h.series[0].date, h.series[0].ic])
    expect(o.series[1].name).toBe('Sector-neutral')
  })
  it('quantile bars colour the cheapest bucket blue and the priciest orange', () => {
    const o = quantileOption({ t, q: h.quantiles as Any, compact: false }) as Any
    const d = o.series[0].data
    expect(d).toHaveLength(h.quantiles!.buckets)
    expect(d[0].itemStyle.color).toBe(t.over)
    expect(d.at(-1).itemStyle.color).toBe(t.under)
  })
})
