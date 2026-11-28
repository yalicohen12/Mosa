// Signal-quality chart builders (pure): IC over time and return by value-gap bucket.
import type { IcBacktest } from '../api/types'
import { fmtSignedPct } from '../format'
import type { ChartTheme } from '../theme'
import { axisText, categoryAxis, FONT, tooltip, valueAxis } from './kit'

type H = IcBacktest['horizons'][number]
const ic2 = (v: number) => `${v < 0 ? '−' : ''}${Math.abs(v).toFixed(2)}`

/** Rank IC at each quarter-end (solid) and its sector-neutral version (dashed), with a zero line: above zero means cheap stocks did better. */
export function icSeriesOption({ t, h, compact }: { t: ChartTheme; h: H; compact: boolean }) {
  const line = (name: string, data: [string, number][], color: string, type: 'solid' | 'dashed', extra: object = {}) =>
    ({ type: 'line', name, data, showSymbol: false, lineStyle: { color, width: type === 'solid' ? 2.4 : 1.6, type }, itemStyle: { color }, ...extra })
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 40 : 48, right: 12, top: 30, bottom: 26 },
    legend: { top: 0, textStyle: axisText(t, 12), itemWidth: 18 },
    tooltip: tooltip(t, { trigger: 'axis', valueFormatter: (v: number) => ic2(v) }),
    xAxis: { type: 'time', axisLabel: { ...axisText(t), hideOverlap: true }, axisLine: { lineStyle: { color: t.border } }, splitLine: { show: false } },
    yAxis: valueAxis(t, ic2, { scale: true }),
    series: [
      line('Rank IC', h.series.map((p) => [p.date, p.ic]), t.accent, 'solid', { markLine: { silent: true, symbol: 'none', label: { show: false }, lineStyle: { color: t.muted, type: 'solid', width: 1 }, data: [{ yAxis: 0 }] } }),
      line('Sector-neutral', h.series.filter((p) => p.ic_sector_neutral != null).map((p) => [p.date, p.ic_sector_neutral!]), t.muted, 'dashed'),
    ],
  }
}

/** Average forward return of each bucket of the value gap, lowest gap (priciest vs value) first. */
export function quantileOption({ t, q, compact }: { t: ChartTheme; q: NonNullable<H['quantiles']>; compact: boolean }) {
  const names = q.buckets === 5 ? ['Q1 priciest', 'Q2', 'Q3', 'Q4', 'Q5 cheapest'] : ['T1 priciest', 'T2', 'T3 cheapest']
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 44 : 52, right: 12, top: 12, bottom: 28 },
    tooltip: tooltip(t, { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v: number) => fmtSignedPct(v, 1) }),
    xAxis: categoryAxis(t, names),
    yAxis: valueAxis(t, (v) => fmtSignedPct(v, 0)),
    series: [{ type: 'bar', name: 'Average return', data: q.means.map((v, i) => ({ value: v, itemStyle: { color: i === q.means.length - 1 ? t.under : i === 0 ? t.over : t.muted } })), barMaxWidth: 56 }],
  }
}
