// Pure option builder for the Financials charts: bars (money) on the left axis, optional lines (percent) on the right.
// Colours avoid the valuation pair (blue/orange mean under/overvalued); series differ by mark and tone.
import type { ChartTheme } from '../theme'
import { axisText, categoryAxis, FONT, refLine, tooltip, valueAxis } from './kit'

export interface StatementSeries { name: string; data: (number | null)[]; color: string }
export interface StatementChartInput {
  t: ChartTheme
  labels: string[]
  bars?: StatementSeries[]   // money, already scaled to the display unit
  lines?: StatementSeries[]  // percent (30 = 30 %)
  unit: string               // axis suffix for bars: "B" or "M"
  linesArePercent?: boolean  // default true; false = plain numbers in `unit` (e.g. share counts)
  median?: number | null     // dashed reference line on the first series, in that series' unit
  compact: boolean
}

const money = (v: number, unit: string) => `${v < 0 ? '−' : ''}$${Math.abs(Math.round(v * 10) / 10).toLocaleString('en-US')}${unit}`
const pct = (v: number) => `${v < 0 ? '−' : ''}${Math.abs(Math.round(v * 10) / 10)}%`

export function statementOption({ t, labels, bars = [], lines = [], unit, compact, linesArePercent = true, median }: StatementChartInput) {
  const medianLine = (fmt: (v: number) => string) => median == null ? {} : {
    markLine: { symbol: 'none', silent: true, animation: false, data: [refLine('yAxis', median, `Median ${fmt(median)}`, t.muted, 'dashed', { position: 'insideEndTop' })] },
  }
  const linesFmt = linesArePercent ? pct : (v: number) => `${Math.round(v).toLocaleString('en-US')}${unit}`
  const hasLines = lines.length > 0, hasBars = bars.length > 0
  return {
    textStyle: { fontFamily: FONT },
    grid: { left: 8, right: hasLines && hasBars ? 8 : 12, top: 30, bottom: compact ? 26 : 24, containLabel: true },
    legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 8, textStyle: axisText(t, 11), icon: 'roundRect' },
    tooltip: tooltip(t, {
      trigger: 'axis', axisPointer: { type: 'shadow' },
      valueFormatter: (v: number | null) => (v == null ? '–' : ''),
      formatter: (ps: { axisValueLabel: string; marker: string; seriesName: string; value: number | null; seriesType: string }[]) =>
        `${ps[0].axisValueLabel}<br/>${ps.map((p) => `${p.marker} ${p.seriesName}: <b>${p.value == null ? '–' : p.seriesType === 'line' ? linesFmt(p.value) : money(p.value, unit)}</b>`).join('<br/>')}`,
    }),
    xAxis: categoryAxis(t, labels, { axisLabel: { ...axisText(t, 11), hideOverlap: true, interval: 'auto' } }),
    yAxis: [
      hasBars ? valueAxis(t, (v) => money(v, unit)) : valueAxis(t, linesFmt),
      ...(hasBars && hasLines ? [valueAxis(t, linesFmt, { splitLine: { show: false }, position: 'right' })] : []),
    ],
    series: [
      ...bars.map((s, i) => ({
        id: s.name, name: s.name, type: 'bar', data: s.data, barMaxWidth: 22, itemStyle: { color: s.color, borderRadius: [2, 2, 0, 0] },
        ...(i === 0 ? medianLine((v) => money(v, unit)) : {}),
      })),
      ...lines.map((s, i) => ({
        id: s.name, name: s.name, type: 'line', yAxisIndex: hasBars ? 1 : 0, data: s.data, connectNulls: true, symbol: 'circle', symbolSize: 5,
        lineStyle: { color: s.color, width: 2, type: i === 0 ? 'solid' : 'dashed' }, itemStyle: { color: s.color },
        ...(!hasBars && i === 0 ? medianLine(linesFmt) : {}),
      })),
    ],
  }
}
