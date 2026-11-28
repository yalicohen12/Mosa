// Portfolio-backtest chart builders (pure): growth lines, per-trade returns, and the settings grid.
import type { PortfolioBacktest, Sweep } from '../api/types'
import { fmtSignedPct } from '../format'
import type { ChartTheme } from '../theme'
import { axisText, categoryAxis, FONT, onColor, tooltip, valueAxis } from './kit'
import type { TradeRow } from '../portfolioStats'

type H = PortfolioBacktest['horizons'][number]
const pct0 = (v: number) => `${Math.round(v * 100)}%`
const pctAxis = (v: number) => `${v >= 0 ? '+' : '−'}${Math.abs(Math.round(v * 100))}%`

export const INDEX_NAMES: Record<string, string> = { SPY: 'S&P 500', QQQ: 'Nasdaq 100' }
/** Blue and orange are the two theme colours that stay apart in light, dark and high-contrast; Summary's tile swatches use the same pair. */
const INDEX_COLOR: Record<string, (t: ChartTheme) => string> = { SPY: (t) => t.under, QQQ: (t) => t.over }

/** Growth since the start, as percent: the rule against holding the same companies, the S&P 500 and the Nasdaq 100. */
export const ruleName = (invert: boolean) => (invert ? 'Buy high, sell low' : 'Buy low, sell high')

export function equityOption({ t, h, invert = false, compact }: { t: ChartTheme; h: H; invert?: boolean; compact: boolean }) {
  const line = (name: string, eq: [string, number][], color: string, width: number, type: 'solid' | 'dashed' | 'dotted') => ({
    type: 'line', name, data: eq.map(([d, v]) => [d, v - 1]), showSymbol: false, lineStyle: { color, width, type }, itemStyle: { color }, z: name === ruleName(invert) ? 5 : 2,
  })
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 44 : 52, right: 12, top: 30, bottom: 26 },
    legend: { top: 0, textStyle: axisText(t, 12), itemWidth: 18 },
    tooltip: tooltip(t, { trigger: 'axis', valueFormatter: (v: number) => pctAxis(v) }),
    xAxis: { type: 'time', axisLabel: { ...axisText(t), hideOverlap: true }, axisLine: { lineStyle: { color: t.border } }, splitLine: { show: false } },
    yAxis: valueAxis(t, pctAxis, { scale: true }),
    series: [
      line(ruleName(invert), h.portfolio.equity, t.accent, 2.6, 'solid'),
      line('Same companies, held', h.benchmark.equity, t.muted, 1.6, 'dashed'),
      ...Object.entries(h.indices).map(([k, v]) => line(INDEX_NAMES[k] ?? k, v.equity, INDEX_COLOR[k](t), 1.8, 'solid')),
    ],
  }
}

/** One bar per trade in the order they were bought: blue = made money, orange = lost it. */
export function tradeBarsOption({ t, rows, compact }: { t: ChartTheme; rows: TradeRow[]; compact: boolean }) {
  const rs = rows.filter((r) => r.ret != null).sort((a, b) => (a.buy < b.buy ? -1 : 1))
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 44 : 52, right: 8, top: 8, bottom: 24 },
    tooltip: tooltip(t, { formatter: (p: { dataIndex: number }) => { const r = rs[p.dataIndex]; return `<b>${r.ticker}</b> ${r.sector}<br/>${r.buy} to ${r.open ? 'now (open)' : r.sell}, ${r.days} days<br/>${fmtSignedPct(r.ret, 1)}` } }),
    xAxis: { ...categoryAxis(t, rs.map((r) => r.ticker)), axisLabel: { ...axisText(t, 10), interval: 0, rotate: 60, hideOverlap: true } },
    yAxis: valueAxis(t, pctAxis),
    series: [{ type: 'bar', data: rs.map((r) => ({ value: r.ret, itemStyle: { color: (r.ret ?? 0) >= 0 ? t.under : t.over, opacity: r.open ? 0.55 : 1 } })), barMaxWidth: 22 }],
  }
}

/** Return of every buy/sell pair for one slots+ranking choice; colour says whether it beat holding the same companies. */
export function sweepHeatmapOption({ t, rows, benchmark, compact }: { t: ChartTheme; rows: Sweep['rows']; benchmark: number; compact: boolean }) {
  const buys = [...new Set(rows.map((c) => c.buy_below))].sort((a, b) => a - b), sells = [...new Set(rows.map((c) => c.sell_above))].sort((a, b) => a - b)
  const data = rows.map((c) => {
    const diff = c.total_return - benchmark, fill = diff >= 0 ? t['heat-under'] : t['heat-over']
    return { value: [sells.indexOf(c.sell_above), buys.indexOf(c.buy_below), diff, c.total_return, c.trades], label: { show: true, color: onColor(fill, t.text), fontSize: compact ? 10 : 12, formatter: fmtSignedPct(c.total_return, 0) } }
  })
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 52 : 64, right: 8, top: 8, bottom: 44 },
    tooltip: tooltip(t, { formatter: (p: { value: number[] }) => `Buy ${pct0(buys[p.value[1]])} below, sell ${pct0(sells[p.value[0]])} above<br/>Return <b>${fmtSignedPct(p.value[3], 0)}</b> (${fmtSignedPct(p.value[2], 0)} vs holding), ${p.value[4]} trades` }),
    xAxis: { ...categoryAxis(t, sells.map(pct0)), name: 'Sell when above value by', nameLocation: 'middle', nameGap: 28, nameTextStyle: axisText(t, 11), splitArea: { show: false } },
    yAxis: { ...categoryAxis(t, buys.map(pct0)), name: 'Buy below by', nameLocation: 'middle', nameGap: compact ? 36 : 44, nameTextStyle: axisText(t, 11), inverse: true },
    visualMap: { type: 'piecewise', show: false, dimension: 2, pieces: [{ gte: 0, color: t['heat-under'] }, { lt: 0, color: t['heat-over'] }] },
    series: [{ type: 'heatmap', data, itemStyle: { borderColor: t.surface, borderWidth: 2 } }],
  }
}
