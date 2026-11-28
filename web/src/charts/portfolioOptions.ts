// Portfolio-backtest chart builders (pure): the portfolio against its benchmark over time, and the optimiser's threshold grid.
import type { Optimised, PortfolioBacktest } from '../api/types'
import { fmtSignedPct } from '../format'
import type { ChartTheme } from '../theme'
import { axisText, categoryAxis, FONT, onColor, tooltip, valueAxis } from './kit'

type Stats = PortfolioBacktest['horizons'][number]['portfolio']
const pct0 = (v: number) => `${Math.round(v * 100)}%`

/** Growth of 100 for the portfolio and for holding the same companies equally, as percent change since the start. */
export function equityOption({ t, portfolio, benchmark, compact }: { t: ChartTheme; portfolio: Stats; benchmark: Stats; compact: boolean }) {
  const dates = portfolio.equity.map((e) => e[0]), at = new Map(benchmark.equity.map((e) => [e[0], e[1]]))
  const fmt = (v: number) => `${v >= 0 ? '+' : '−'}${Math.abs(Math.round(v * 100))}%`
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 44 : 52, right: 12, top: 28, bottom: 28 },
    legend: { top: 0, textStyle: axisText(t, 12) },
    tooltip: tooltip(t, { trigger: 'axis', valueFormatter: (v: number) => fmt(v) }),
    xAxis: categoryAxis(t, dates, { boundaryGap: false, axisLabel: { ...axisText(t), formatter: (d: string) => d.slice(0, 7), hideOverlap: true } }),
    yAxis: valueAxis(t, fmt, { scale: true }),
    series: [
      { type: 'line', name: 'Buy below value, sell above', data: portfolio.equity.map((e) => e[1] - 1), showSymbol: false, lineStyle: { color: t.accent, width: 2 } },
      { type: 'line', name: 'Just hold the same companies', data: dates.map((d) => (at.get(d) ?? NaN) - 1), showSymbol: false, lineStyle: { color: t.muted, width: 1.5, type: 'dashed' } },
    ],
  }
}

/** One cell per (buy below, sell above); the number is the return in that window, colour says whether it beat holding. */
export function optimiseHeatmapOption({ t, o, compact }: { t: ChartTheme; o: Optimised; compact: boolean }) {
  const buys = [...new Set(o.cells.map((c) => c.buy_below))], sells = [...new Set(o.cells.map((c) => c.sell_above))]
  const data = o.cells.map((c) => {
    const diff = c.total_return - o.benchmark_return, fill = diff >= 0 ? t['heat-under'] : t['heat-over']
    return { value: [sells.indexOf(c.sell_above), buys.indexOf(c.buy_below), diff, c.total_return, c.trades], label: { show: true, color: onColor(fill, t.text), fontSize: compact ? 10 : 12, formatter: fmtSignedPct(c.total_return, 0) } }
  })
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 52 : 64, right: 8, top: 8, bottom: 44 },
    tooltip: tooltip(t, { formatter: (p: { value: number[] }) => `Buy ${pct0(buys[p.value[1]])} below, sell ${pct0(sells[p.value[0]])} above<br/>Return <b>${fmtSignedPct(p.value[3], 0)}</b> (${fmtSignedPct(p.value[2], 0)} vs holding), ${p.value[4]} trades` }),
    xAxis: { ...categoryAxis(t, sells.map(pct0)), name: 'Sell when price is above value by', nameLocation: 'middle', nameGap: 28, nameTextStyle: axisText(t, 11), splitArea: { show: false } },
    yAxis: { ...categoryAxis(t, buys.map(pct0)), name: 'Buy below by', nameLocation: 'middle', nameGap: compact ? 36 : 44, nameTextStyle: axisText(t, 11), inverse: true },
    visualMap: { type: 'piecewise', show: false, dimension: 2, pieces: [{ gte: 0, color: t['heat-under'] }, { lt: 0, color: t['heat-over'] }] },
    series: [{ type: 'heatmap', data, itemStyle: { borderColor: t.surface, borderWidth: 2 } }],
  }
}
