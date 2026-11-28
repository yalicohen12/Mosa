// Value-backtest chart builders (pure): a grid heatmap of strategy return minus buy-and-hold, and the price/value walk with trade markers.
import type { ValueBacktest } from '../api/types'
import { fmtSignedPct, fmtUsd } from '../format'
import type { ChartTheme } from '../theme'
import { axisText, categoryAxis, fmtAxisUsd, FONT, onColor, tooltip, valueAxis } from './kit'

type Res = ValueBacktest['grid'][number]
const pct0 = (v: number) => `${Math.round(v * 100)}%`

/** One cell per (buy below, sell above) pair, coloured and labelled by how much it beat (blue) or trailed (orange) buy-and-hold. */
export function backtestHeatmapOption({ t, grid, benchmark, compact }: { t: ChartTheme; grid: Res[]; benchmark: Res; compact: boolean }) {
  const buys = [...new Set(grid.map((g) => g.buy_below))], sells = [...new Set(grid.map((g) => g.sell_above))]
  const data = grid.map((g) => {
    const diff = g.total_return - benchmark.total_return, fill = diff >= 0 ? t['heat-under'] : t['heat-over']
    return { value: [sells.indexOf(g.sell_above), buys.indexOf(g.buy_below), diff, g.total_return, g.trades.length], label: { show: true, color: onColor(fill, t.text), fontSize: compact ? 10 : 12, formatter: fmtSignedPct(diff, 0) } }
  })
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 52 : 64, right: 8, top: 8, bottom: 44 },
    tooltip: tooltip(t, { formatter: (p: { value: number[] }) => `Buy ${pct0(buys[p.value[1]])} below, sell ${pct0(sells[p.value[0]])} above<br/>Return <b>${fmtSignedPct(p.value[3], 0)}</b> (${fmtSignedPct(p.value[2], 0)} vs buy-and-hold), ${p.value[4]} trades` }),
    xAxis: { ...categoryAxis(t, sells.map(pct0)), name: 'Sell when price is above value by', nameLocation: 'middle', nameGap: 28, nameTextStyle: axisText(t, 11), splitArea: { show: false } },
    yAxis: { ...categoryAxis(t, buys.map(pct0)), name: 'Buy below by', nameLocation: 'middle', nameGap: compact ? 36 : 44, nameTextStyle: axisText(t, 11), inverse: true },
    // heatmap needs a visualMap (ECharts throws without one); hidden, it just colours cells blue when ahead of buy-and-hold and orange when behind
    visualMap: { type: 'piecewise', show: false, dimension: 2, pieces: [{ gte: 0, color: t['heat-under'] }, { lt: 0, color: t['heat-over'] }] },
    series: [{ type: 'heatmap', data, itemStyle: { borderColor: t.surface, borderWidth: 2 } }],
  }
}

/** Price line, the value in force (stepped between quarter-ends) and the selected strategy's buy/sell markers (an open trade has no sell marker). */
export function backtestWalkOption({ t, walk, trades, compact }: { t: ChartTheme; walk: ValueBacktest['walk']; trades: Res['trades']; compact: boolean }) {
  const dates = walk.map((w) => w.date), at = new Map(walk.map((w) => [w.date, w.close]))
  const mark = (pts: [string, number][], color: string, symbol: string, name: string) => ({
    type: 'scatter', name, data: pts, symbol, symbolSize: compact ? 9 : 12, itemStyle: { color }, z: 5,
  })
  const buys = trades.map((x) => [x.buy_date, x.buy_price] as [string, number])
  const sells = trades.filter((x) => x.sell_date && x.sell_price != null).map((x) => [x.sell_date!, x.sell_price!] as [string, number])
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: 48, right: 12, top: 12, bottom: 28 },
    tooltip: tooltip(t, { trigger: 'axis', formatter: (p: { dataIndex: number }[]) => { const w = walk[p[0].dataIndex]; return `${w.date}<br/>Price <b>${fmtUsd(w.close)}</b><br/><span style="color:${t.muted}">Value ${fmtUsd(w.value, 0)}, price ${fmtSignedPct(w.close / w.value - 1, 0)} vs value</span>` } }),
    xAxis: categoryAxis(t, dates, { boundaryGap: false, axisLabel: { ...axisText(t), formatter: (d: string) => d.slice(0, 7), hideOverlap: true } }),
    yAxis: valueAxis(t, fmtAxisUsd, { scale: true }),
    series: [
      { type: 'line', name: 'Price', data: walk.map((w) => w.close), showSymbol: false, lineStyle: { color: t.text, width: 1.5 } },
      { type: 'line', name: 'Mosa value', data: walk.map((w) => w.value), step: 'end', showSymbol: false, lineStyle: { color: t.accent, width: 1.5, type: 'dashed' } },
      mark(buys.filter(([d]) => at.has(d)), t.under, 'triangle', 'Buy'),
      mark(sells.filter(([d]) => at.has(d)), t.over, 'diamond', 'Sell'),
    ],
  }
}
