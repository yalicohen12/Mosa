// Portfolio-backtest chart builders (pure): growth lines, per-trade returns, and the settings grid.
import type { PortfolioBacktest, Sweep, TradeWalk } from '../api/types'
import { fmtSignedPct, fmtUsd } from '../format'
import type { ChartTheme } from '../theme'
import { axisText, categoryAxis, fmtAxisUsd, FONT, onColor, tooltip, valueAxis } from './kit'
import type { TradeRow } from '../portfolioStats'

type H = PortfolioBacktest['horizons'][number]
const pct0 = (v: number) => `${Math.round(v * 100)}%`
const pctAxis = (v: number) => `${v >= 0 ? '+' : '−'}${Math.abs(Math.round(v * 100))}%`

export const INDEX_NAMES: Record<string, string> = { SPY: 'S&P 500', RSP: 'S&P 500 equal weight', QQQ: 'Nasdaq 100' }
/** Blue and orange are the two theme colours that stay apart in light, dark and high-contrast; Summary's tile swatches use the same pair. */
const INDEX_COLOR: Record<string, (t: ChartTheme) => string> = { SPY: (t) => t.under, RSP: (t) => t.warn, QQQ: (t) => t.over }

/** Growth since the start, as percent: the rule against holding the same companies, the S&P 500 and the Nasdaq 100. */
export const ruleName = (invert: boolean) => (invert ? 'Mosa value rule (mirror)' : 'Mosa value rule')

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

/** Return of every buy/sell pair for one slots+ranking choice; colour says whether it beat holding the same companies. */
export function sweepHeatmapOption({ t, rows, benchmark, compact }: { t: ChartTheme; rows: Sweep['rows']; benchmark: number; compact: boolean }) {
  const held = [...new Set(rows.map((c) => c.slots))].sort((a, b) => a - b), sells = [...new Set(rows.map((c) => c.sell_above))].sort((a, b) => a - b)
  const data = rows.map((c) => {
    const diff = c.total_return - benchmark, fill = diff >= 0 ? t['heat-under'] : t['heat-over']
    return { value: [sells.indexOf(c.sell_above), held.indexOf(c.slots), diff, c.total_return, c.trades], label: { show: true, color: onColor(fill, t.text), fontSize: compact ? 10 : 12, formatter: fmtSignedPct(c.total_return, 0) } }
  })
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: compact ? 52 : 64, right: 8, top: 8, bottom: 44 },
    tooltip: tooltip(t, { formatter: (p: { value: number[] }) => `Hold ${held[p.value[1]]} stocks, sell ${pct0(sells[p.value[0]])} above value<br/>Return <b>${fmtSignedPct(p.value[3], 0)}</b> (${fmtSignedPct(p.value[2], 0)} vs holding), ${p.value[4]} trades` }),
    xAxis: { ...categoryAxis(t, sells.map(pct0)), name: 'Sell when above value by', nameLocation: 'middle', nameGap: 28, nameTextStyle: axisText(t, 11), splitArea: { show: false } },
    yAxis: { ...categoryAxis(t, held.map((n) => `${n} stocks`)), name: '', nameLocation: 'middle', nameGap: compact ? 36 : 44, nameTextStyle: axisText(t, 11), inverse: true },
    visualMap: { type: 'piecewise', show: false, dimension: 2, pieces: [{ gte: 0, color: t['heat-under'] }, { lt: 0, color: t['heat-over'] }] },
    series: [{ type: 'heatmap', data, itemStyle: { borderColor: t.surface, borderWidth: 2 } }],
  }
}

export const tradeId = (r: Pick<TradeRow, 'ticker' | 'buy'>) => `${r.ticker} ${r.buy}`

interface TipParam { seriesType: string; seriesName?: string; value?: unknown; axisValue?: number | string }
const ms = (d: unknown) => (typeof d === 'number' ? d : Date.parse(String(d)))

/** Tooltip body for the trades chart. Hovering a marker describes that trade; otherwise the walk point at or just
 *  before the hovered date (found by date, not dataIndex: scatter indexes and the thinned walk's indexes differ). */
export function stockTradeTip(p: TipParam[], walk: TradeWalk['points'], rows: TradeRow[]): string {
  const mk = p.find((x) => x.seriesType === 'scatter' && Array.isArray(x.value))
  if (mk) {
    const [d, price] = mk.value as [string, number], sold = mk.seriesName === 'Sold'
    const r = rows.find((x) => (sold ? x.sell : x.buy) === d && (sold ? x.sellPrice : x.buyPrice) === price) ?? rows.find((x) => (sold ? x.sell : x.buy) === d)
    if (r) {
      const ret = r.ret == null ? '' : `, ${fmtSignedPct(r.ret, 1)}`
      return sold ? `Sold ${d} @ ${fmtUsd(price)}${ret}, held ${r.days} days` : `Bought ${d} @ ${fmtUsd(price)}${r.open ? `${ret}, held ${r.days} days so far` : ''}`
    }
  }
  const line = p.find((x) => x.seriesType === 'line')
  const at = ms(Array.isArray(line?.value) ? line.value[0] : p[0]?.axisValue)
  let w: TradeWalk['points'][number] | undefined
  for (const x of walk) if (Date.parse(x.date) <= at) w = x
  w ??= walk[0]
  return w ? `${w.date}<br/>Price <b>${fmtUsd(w.close)}</b><br/>Mosa value ${fmtUsd(w.value, 0)} (price ${fmtSignedPct(w.close / w.value - 1, 0)})` : ''
}

/** One stock's price against Mosa's value, with each trade of it marked (▲ bought, ◆ sold) and its holding period shaded
 *  blue (won), orange (lost) or grey (still held). `mini` is the small-multiples version: no legend, lighter text. */
export function stockTradesOption({ t, walk, rows, end, compact, mini = false }: { t: ChartTheme; walk: TradeWalk['points']; rows: TradeRow[]; end: string; compact: boolean; mini?: boolean }) {
  const px = (k: 'close' | 'value') => walk.map((w) => [w.date, w[k]])
  const buys = rows.map((r) => [r.buy, r.buyPrice]), sells = rows.filter((r) => r.sell && r.sellPrice != null).map((r) => [r.sell!, r.sellPrice!])
  const shade = (r: TradeRow) => [{ xAxis: r.buy, itemStyle: { color: r.ret == null ? t.muted : r.ret >= 0 ? t.under : t.over, opacity: 0.16 } }, { xAxis: r.sell ?? end }]
  const dot = (data: (string | number)[][], color: string, symbol: string, name: string) => ({ type: 'scatter', name, data, symbol, symbolSize: mini ? 8 : compact ? 10 : 13, itemStyle: { color, borderColor: t.surface, borderWidth: 1 }, z: 6 })
  return {
    animation: false, textStyle: { fontFamily: FONT },
    grid: { left: mini ? 40 : compact ? 44 : 52, right: 10, top: mini ? 6 : 28, bottom: 22 },
    legend: mini ? { show: false } : { top: 0, data: ['Price', 'Mosa value', 'Bought', 'Sold'], textStyle: axisText(t, 12), itemWidth: 16 },
    tooltip: tooltip(t, { trigger: 'axis', axisPointer: { type: 'line' }, formatter: (p: TipParam[]) => stockTradeTip(p, walk, rows) }),
    xAxis: { type: 'time', axisLabel: { ...axisText(t, mini ? 10 : 12), hideOverlap: true }, axisLine: { lineStyle: { color: t.border } }, splitLine: { show: false } },
    yAxis: valueAxis(t, fmtAxisUsd, { scale: true, min: (v: { min: number }) => Math.max(0, Math.floor(v.min * 0.85)), axisLabel: { ...axisText(t, mini ? 10 : 12), formatter: fmtAxisUsd } }),
    series: [
      { type: 'line', name: 'Price', data: px('close'), showSymbol: false, lineStyle: { color: t.text, width: 1.5 }, z: 3, markArea: { silent: true, data: rows.map(shade) } },
      { type: 'line', name: 'Mosa value', data: px('value'), step: 'end', showSymbol: false, lineStyle: { color: t.accent, width: 1.8, type: 'dashed' }, z: 2 },
      dot(buys, t.under, 'triangle', 'Bought'), dot(sells, t.over, 'diamond', 'Sold'),
    ],
  }
}
