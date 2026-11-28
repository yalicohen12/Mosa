// Pure ECharts option builders (no DOM, no React): tested in options.test.ts.
// Conventions: price = neutral ink; value marks coloured by valuation semantics (blue cheap / orange dear, kit.valueColor);
// "your value" = primary; stable series ids so merge-mode updates can tween; labels de-collided, never clipped.
import type { MCResult, MultStats, SensitivityGrid } from '../api/types'
import { fmtPct, fmtSignedPct, fmtUsd, fmtX } from '../format'
import type { ChartTheme } from '../theme'
import { axisText, categoryAxis, fmtAxisUsd, FONT, mixHex, niceBounds, onColor, refLine, spreadLabels, tooltip, valueAxis, valueColor } from './kit'

type Grid2 = (number | null)[][]

// ---- price vs value ------------------------------------------------------------------------------------------------

export interface PriceValueInput {
  t: ChartTheme
  prices: [string, number][]
  sv: { bear: number; base: number; bull: number }
  /** the live (user-assumption) value */
  live?: number
  label: string
  price: number | null
  compact: boolean
  /** chart height in px, used to de-collide labels */
  height: number
  /** point-in-time values at past quarter-ends (ADR 029): replaces the flat bear/base/bull lines with a band and a value line over time */
  history?: { date: string; bear: number; base: number; bull: number }[]
}

const dateFmt = (d: string | number) => new Date(d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

export function priceValueOption(i: PriceValueInput) {
  const { t, prices, sv, live, label, compact, height } = i
  const price = i.price ?? (prices.length ? prices[prices.length - 1][1] : null)
  const hist = i.history?.length ? i.history : null
  const vals = [sv.bear, sv.base, sv.bull, live, price, ...prices.map((p) => p[1]), ...(hist?.flatMap((h) => [h.bear, h.base, h.bull]) ?? [])].filter((v): v is number => v != null && Number.isFinite(v))
  const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * 0.05
  const { min, max, step } = niceBounds(lo >= 0 ? Math.max(0, lo - pad) : lo - pad, hi + pad, 4)
  const top = 12, bottom = 24
  const px = (v: number) => ((max - v) / (max - min)) * (height - top - bottom)
  const yours = compact ? (label.startsWith('Your') ? 'You' : 'Mosa') : label
  const defs: { v: number; text: string; color: string; style: 'solid' | 'dashed' | 'dotted'; width?: number }[] = [
    { v: sv.bull, text: `Bull ${fmtUsd(sv.bull, 0)}`, color: valueColor(sv.bull, price, t), style: 'dashed' },
    { v: sv.base, text: `Base ${fmtUsd(sv.base, 0)}`, color: valueColor(sv.base, price, t), style: 'solid' },
    { v: sv.bear, text: `Bear ${fmtUsd(sv.bear, 0)}`, color: valueColor(sv.bear, price, t), style: 'dashed' },
  ]
  if (price != null) defs.push({ v: price, text: `Price ${fmtUsd(price, 0)}`, color: t.text, style: 'dotted' })
  if (live != null) defs.push({ v: live, text: `${yours} ${fmtUsd(live, 0)}`, color: t.accent, style: 'solid', width: 2 })
  const dy = spreadLabels(defs.map((d) => px(d.v)), 13)
  const lines = defs.map((d, k) => refLine('yAxis', d.v, d.text, d.color, d.style, { width: d.width, position: 'end', dy: dy[k] }))
  const histSeries = hist ? historySeries({ t, hist, sv, live, price, prices, yours, px, compact }) : null
  return {
    textStyle: { fontFamily: FONT },
    grid: { left: 44, right: compact ? 76 : 108, top, bottom },
    tooltip: tooltip(t, {
      trigger: 'axis', axisPointer: { type: 'line', lineStyle: { color: t.muted, opacity: 0.5 } },
      formatter: (p: { value: [string, number] }[]) => {
        const [d, v] = p[0].value
        const h = hist && [...hist].reverse().find((x) => x.date <= new Date(d).toISOString().slice(0, 10))
        if (h) return `${dateFmt(d)}<br/>Price <b>${fmtUsd(v)}</b><br/><span style="color:${t.muted}">Value then (${dateFmt(h.date)}): <b>${fmtUsd(h.base, 0)}</b>, range ${fmtUsd(h.bear, 0)} to ${fmtUsd(h.bull, 0)}; price ${fmtSignedPct(v / h.base - 1, 0)} vs value</span>`
        return `${dateFmt(d)}<br/>Price <b>${fmtUsd(v)}</b><br/><span style="color:${t.muted}">${fmtSignedPct(v / sv.base - 1, 0)} vs base value ${fmtUsd(sv.base, 0)}</span>`
      },
    }),
    xAxis: { type: 'time', splitNumber: compact ? 3 : 5, axisLine: { lineStyle: { color: t.border } }, axisTick: { show: false }, axisLabel: { ...axisText(t), hideOverlap: true }, splitLine: { show: false } },
    yAxis: valueAxis(t, fmtAxisUsd, { min, max, interval: step }),
    series: [
      { id: 'price', name: 'Price', type: 'line', showSymbol: false, data: prices, lineStyle: { color: t['chart-line'], width: 1.5 }, itemStyle: { color: t['chart-line'] }, areaStyle: { color: t['chart-line'], opacity: 0.07 } },
      ...(histSeries ?? [{
        id: 'value', name: 'Value', type: 'line', data: [], silent: true,
        markLine: { symbol: 'none', silent: true, data: lines },
        markArea: { silent: true, itemStyle: { color: t['chart-line'], opacity: 0.06 }, data: [[{ yAxis: sv.bear }, { yAxis: sv.bull }]] },
      }]),
    ],
  }
}

/** Bear-to-bull band and base-value line over past quarter-ends, extended to today's values so it meets the headline; price keeps one dotted level line. */
function historySeries({ t, hist, sv, live, price, prices, yours, px, compact }: {
  t: ChartTheme; hist: NonNullable<PriceValueInput['history']>; sv: PriceValueInput['sv']; live?: number; price: number | null
  prices: [string, number][]; yours: string; px: (v: number) => number; compact: boolean
}) {
  const end = prices.length ? prices[prices.length - 1][0] : hist[hist.length - 1].date
  const rows = [...hist.filter((h) => h.date < end.slice(0, 10)), { date: end, bear: sv.bear, base: live ?? sv.base, bull: sv.bull }]
  const tail = rows[rows.length - 1]
  const ends = [
    { key: 'bull', v: tail.bull, text: `Bull ${fmtUsd(tail.bull, 0)}`, color: valueColor(tail.bull, price, t) },
    { key: 'base', v: tail.base, text: `${live != null ? yours : 'Base'} ${fmtUsd(tail.base, 0)}`, color: t.accent },
    { key: 'bear', v: tail.bear, text: `Bear ${fmtUsd(tail.bear, 0)}`, color: valueColor(tail.bear, price, t) },
    ...(price != null ? [{ key: 'price', v: price, text: `Price ${fmtUsd(price, 0)}`, color: t.text }] : []),
  ]
  const dy = spreadLabels(ends.map((e) => px(e.v)), 13)
  const lab = (key: string) => {
    const k = ends.findIndex((e) => e.key === key)
    return k < 0 ? undefined : { show: true, formatter: ends[k].text, color: ends[k].color, fontSize: 11, fontFamily: FONT, offset: [0, dy[k]], distance: 6 }
  }
  const quiet = { type: 'line' as const, silent: true, symbol: 'none', lineStyle: { width: 0 }, smooth: false }
  return [
    { id: 'band-lo', name: 'Bear', stack: 'band', ...quiet, data: rows.map((r) => [r.date, r.bear]), areaStyle: { opacity: 0 }, endLabel: lab('bear') },
    { id: 'band-hi', name: 'Bull', stack: 'band', ...quiet, data: rows.map((r) => [r.date, r.bull - r.bear]), areaStyle: { color: t['chart-line'], opacity: 0.14 }, endLabel: lab('bull') },
    {
      id: 'hist-value', name: 'Value', type: 'line', silent: true, data: rows.map((r) => [r.date, r.base]), symbolSize: compact ? 4 : 6,
      lineStyle: { color: t.accent, width: 2 }, itemStyle: { color: t.accent }, endLabel: lab('base'),
      markLine: price == null ? undefined : { symbol: 'none', silent: true, data: [refLine('yAxis', price, ends[ends.length - 1].text, t.text, 'dotted', { position: 'end', dy: dy[ends.length - 1] })] },
    },
  ]
}

// ---- sensitivity heatmap -------------------------------------------------------------------------------------------

export const HEAT_RANGE = 0.5 // colour scale spans -50 % .. +50 % upside
export const axisFmt = (param: string, v: number) => (param === 'exit_ebitda_multiple' ? `${v.toFixed(1)}x` : param === 'terminal_growth' ? fmtPct(v, 2) : fmtPct(v, 1))
export const paramLabel = (p: string) => ({ wacc: 'WACC', terminal_growth: 'g', revenue_growth_y1: 'Growth Y1', ebit_margin_target: 'Margin', exit_ebitda_multiple: 'Exit multiple', cost_of_equity: 'Ke', roe_end: 'Sustainable ROE' })[p] ?? p

/** Linear blend of two same-shape grids; nulls and shape changes jump to the target (nothing sensible to interpolate). */
export function lerpGrid(a: Grid2 | undefined, b: Grid2 | undefined, k: number): Grid2 | undefined {
  if (!a || !b) return b
  return b.map((row, y) => row.map((v, x) => { const p = a[y]?.[x]; return v == null || p == null ? v : p + (v - p) * k }))
}

/** CSS background for a table cell on the same diverging scale as the canvas (centre = card). */
export const heatCss = (u: number | null) => {
  if (u == null) return 'var(--border)'
  const p = Math.round(Math.min(1, Math.abs(u) / HEAT_RANGE) * 100)
  return `color-mix(in srgb, var(${u >= 0 ? '--heat-under' : '--heat-over'}) ${p}%, var(--card))`
}

/** Why a heatmap cell has no value, in words (#266). The engine sends a code per empty cell; older payloads have none. */
const NA_TEXT: Record<string, string> = {
  growth_above_risk_free: 'terminal growth is above the risk-free rate, which no company can sustain forever',
  spread_too_small: 'the discount rate is too close to terminal growth, so the terminal value is undefined',
  invalid: 'the model has no finite value for these inputs',
}
export const naText = (code: string | null | undefined) => NA_TEXT[code ?? 'invalid'] ?? NA_TEXT.invalid
export const naReason = (grid: SensitivityGrid, yi: number, xi: number) => naText(grid.na_reason?.[yi]?.[xi])

type Cell = [number, number, number | null, number | null]

/** The colour the visual map paints for an upside: the over -> surface -> under ramp, clamped at +/- HEAT_RANGE. */
export function heatFill(t: ChartTheme, u: number): string {
  const k = Math.max(-1, Math.min(1, u / HEAT_RANGE))
  return k >= 0 ? mixHex(t.surface, t['heat-under'], k) : mixHex(t.surface, t['heat-over'], -k)
}
export interface HeatmapInput { t: ChartTheme; grid: SensitivityGrid; values: Grid2; upside: Grid2; compact: boolean }

export function heatmapOption({ t, grid, values, upside, compact }: HeatmapInput) {
  const [by, bx] = grid.base_cell
  const cells = values.flatMap((row, yi) => row.map((v, xi) => {
    const itemStyle: Record<string, unknown> = {}
    if (yi === by && xi === bx) { itemStyle.borderColor = t.text; itemStyle.borderWidth = 3 }
    const u = upside[yi]?.[xi] ?? null
    // label colour checked against the cell's own ramp colour (#78), so text stays >= 4.5:1 at both ends of the scale
    const label = u == null ? undefined : { color: onColor(heatFill(t, u), t.text) }
    return { value: [xi, yi, v, u] as Cell, itemStyle, label }
  }))
  // infeasible cells: their own series (outside the visual map) so they render as hatched "n/a" instead of a blank gap
  const data = cells.filter((c) => c.value[2] != null)
  const na = cells.filter((c) => c.value[2] == null)
  const xl = paramLabel(grid.x.param), yl = paramLabel(grid.y.param)
  return {
    animation: false, // the colour tween is driven by useTween (ECharts re-creates heatmap cells instead of morphing them)
    textStyle: { fontFamily: FONT },
    grid: { left: compact ? 50 : 60, right: 8, top: 8, bottom: 40 },
    tooltip: tooltip(t, {
      formatter: (p: { value: Cell }) => {
        const [xi, yi, v, u] = p.value
        return `${xl} <b>${axisFmt(grid.x.param, grid.x.values[xi])}</b> · ${yl} <b>${axisFmt(grid.y.param, grid.y.values[yi])}</b><br/>${v == null ? `n/a: ${naReason(grid, yi, xi)}` : `<b>${fmtUsd(v, 1)}</b>/share (${fmtSignedPct(u, 0)} vs price)`}`
      },
    }),
    xAxis: categoryAxis(t, grid.x.values.map((v) => axisFmt(grid.x.param, v)), { name: xl, nameLocation: 'middle', nameGap: 26, nameTextStyle: axisText(t), axisLine: { show: false }, splitArea: { show: false } }),
    yAxis: categoryAxis(t, grid.y.values.map((v) => axisFmt(grid.y.param, v)), { name: yl, nameTextStyle: axisText(t), axisLine: { show: false } }),
    // ECharts requires a visualMap on every heatmap series (its dev build throws otherwise): the n/a series gets a flat one
    visualMap: [
      { show: false, type: 'continuous', seriesIndex: 0, dimension: 3, min: -HEAT_RANGE, max: HEAT_RANGE, inRange: { color: [t['heat-over'], t.surface, t['heat-under']] }, outOfRange: { color: t.border } },
      { show: false, type: 'piecewise', seriesIndex: 1, dimension: 0, pieces: [{ min: -Infinity, max: Infinity, color: t.surface }] },
    ],
    series: [{
      id: 'sens', type: 'heatmap', data,
      label: { show: true, color: t.text, fontSize: compact ? 10 : 11, fontFamily: FONT, formatter: (p: { value: Cell }) => (p.value[2] == null ? '' : `$${Math.round(p.value[2])}`) },
      itemStyle: { borderColor: t.surface, borderWidth: 1 },
      emphasis: { itemStyle: { borderColor: t.text, borderWidth: 2 } },
    }, {
      id: 'sens-na', type: 'heatmap', data: na, silent: false,
      label: { show: true, color: t.muted, fontSize: compact ? 10 : 11, fontFamily: FONT, formatter: () => 'n/a' },
      itemStyle: { color: t.surface, borderColor: t.border, borderWidth: 1,
        decal: { symbol: 'rect', symbolSize: 1, color: t.border, dashArrayX: [1, 0], dashArrayY: [2, 5], rotation: -Math.PI / 4 } },
      emphasis: { disabled: true },
    }],
  }
}

// ---- Monte Carlo histogram -----------------------------------------------------------------------------------------

export type HistInput = Pick<MCResult, 'histogram' | 'percentiles' | 'current_value' | 'price' | 'n' | 'prob_above_price'>

export function histogramOption({ t, r, compact }: { t: ChartTheme; r: HistInput; compact: boolean }) {
  const { edges, counts } = r.histogram
  const lo = edges[0], hi = edges[edges.length - 1]
  const w = (hi - lo) / counts.length
  const mid = counts.map((_, i) => edges[i] + w / 2)
  const inside = (v: number) => v >= lo && v <= hi
  const plotW = (compact ? 340 : 640) - 56
  const px = (v: number) => ((v - lo) / (hi - lo)) * plotW
  const labelled = [
    { v: r.percentiles.p50, text: `Median ${fmtUsd(r.percentiles.p50, 0)}`, color: t.muted, style: 'dashed' as const },
    { v: r.current_value, text: `Current inputs ${fmtUsd(r.current_value, 0)}`, color: t.accent, style: 'solid' as const },
    ...(r.price != null && inside(r.price) ? [{ v: r.price, text: `Price ${fmtUsd(r.price, 0)}`, color: t.text, style: 'solid' as const }] : []),
  ].filter((d) => inside(d.v))
  const dx = spreadLabels(labelled.map((d) => px(d.v)), compact ? 70 : 84)
  const edge = [['P5', r.percentiles.p5], ['P95', r.percentiles.p95]] as const
  const lines: object[] = [
    ...edge.filter(([, v]) => inside(v)).map(([n, v]) => ({ ...refLine('xAxis', v, n, t.muted, 'dotted'), label: { show: false } })),
    ...labelled.map((d, k) => { const l = refLine('xAxis', d.v, d.text, d.color, d.style, { position: 'end' }); return { ...l, label: { ...l.label, offset: [dx[k], 0] } } }),
  ]
  const showP = r.price != null && inside(r.price) && r.prob_above_price != null
  return {
    textStyle: { fontFamily: FONT },
    grid: { left: 12, right: 16, top: 34, bottom: 28 },
    tooltip: tooltip(t, {
      trigger: 'axis', axisPointer: { type: 'shadow' },
      formatter: (p: { dataIndex: number }[]) => {
        const i = p[0].dataIndex
        return `${fmtUsd(edges[i], 0)} – ${fmtUsd(edges[i + 1], 0)} per share<br/><b>${((counts[i] / r.n) * 100).toFixed(1)}%</b> of draws`
      },
    }),
    xAxis: [
      categoryAxis(t, mid.map((m) => Math.round(m)), { axisLabel: { ...axisText(t), formatter: (v: string) => `$${v}`, hideOverlap: true } }),
      { type: 'value', min: lo, max: hi, show: false },
    ],
    yAxis: { type: 'value', axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false }, splitLine: { show: false } },
    series: [
      {
        id: 'marks', type: 'line', xAxisIndex: 1, data: [], silent: true,
        markLine: { symbol: 'none', silent: true, data: lines },
        markArea: showP ? {
          silent: true, itemStyle: { color: t.under, opacity: 0.07 },
          label: { show: true, position: 'insideTopRight', color: t.under, fontSize: 11, fontFamily: FONT, formatter: `P(value > price) ${fmtPct(r.prob_above_price, 0)}` },
          data: [[{ xAxis: r.price! }, { xAxis: hi }]],
        } : undefined,
      },
      { id: 'bars', name: 'Draws', type: 'bar', barCategoryGap: '8%', data: counts.map((c, i) => ({ value: c, itemStyle: { color: r.price == null ? t.accent : mid[i] >= r.price ? t.under : t.over, opacity: 0.8 } })) },
    ],
  }
}

// ---- tornado -------------------------------------------------------------------------------------------------------

export interface TornadoRow { variable: string; label: string; low_input: string; high_input: string; low_value: number; high_value: number; variance_share: number }

export function tornadoOption({ t, rows: raw, current, compact }: { t: ChartTheme; rows: TornadoRow[]; current: number; compact: boolean }) {
  const rows = raw.map((x) => {
    const a = Math.min(x.low_value, x.high_value), b = Math.max(x.low_value, x.high_value), m = Math.min(b, Math.max(a, current))
    return { ...x, a, b, left: m - a, right: b - m }
  })
  const lo = Math.min(current, ...rows.map((x) => x.a)), hi = Math.max(current, ...rows.map((x) => x.b))
  const { min, max, step } = niceBounds(lo - (hi - lo) * 0.06, hi + (hi - lo) * 0.06, 4)
  return {
    textStyle: { fontFamily: FONT },
    grid: { left: compact ? 112 : 196, right: 20, top: compact ? 40 : 30, bottom: 24 },
    // compact: the legend moves left and the plot down, so the "DCF $x" marker label above the plot never overlaps it
    legend: { top: 0, ...(compact ? { left: 8 } : { right: 8 }), itemWidth: 12, itemHeight: 8, textStyle: axisText(t), data: ['Input low', 'Input high'] },
    tooltip: tooltip(t, {
      trigger: 'item',
      formatter: (p: { dataIndex: number }) => {
        const x = rows[p.dataIndex]
        return `<strong>${x.label}</strong><br/>${x.low_input} → <b>${fmtUsd(x.low_value)}</b><br/>${x.high_input} → <b>${fmtUsd(x.high_value)}</b><br/>${(x.variance_share * 100).toFixed(0)}% of variance`
      },
    }),
    xAxis: valueAxis(t, fmtAxisUsd, { min, max, interval: step }),
    yAxis: categoryAxis(t, rows.map((x) => (compact ? x.label : `${x.label} · ${(x.variance_share * 100).toFixed(0)}%`)), { inverse: true, axisLabel: { ...axisText(t, compact ? 10 : 11), color: t.text, width: compact ? 104 : 186, overflow: 'truncate' } }),
    series: [
      { id: 'base', type: 'bar', stack: 's', silent: true, itemStyle: { color: 'transparent' }, data: rows.map((x) => x.a), tooltip: { show: false } },
      { id: 'low', name: 'Input low', type: 'bar', stack: 's', barWidth: 16, itemStyle: { color: t['chart-line'], opacity: 0.85 }, data: rows.map((x) => x.left) },
      {
        id: 'high', name: 'Input high', type: 'bar', stack: 's', barWidth: 16, itemStyle: { color: t.accent, opacity: 0.85 }, data: rows.map((x) => x.right),
        markLine: { symbol: 'none', silent: true, data: [refLine('xAxis', current, `Current inputs ${fmtUsd(current, 0)}`, t.accent, 'solid', { position: 'start' })] },
      },
    ],
  }
}

// ---- one multiple: target vs peers ---------------------------------------------------------------------------------

export interface MultipleInput {
  t: ChartTheme
  label: string
  /** highest first (relative.multBars) */
  bars: { ticker: string; v: number; target: boolean }[]
  stats: MultStats | null
  /** large = detail / expanded view (value labels, median label, bigger bars); false = small-multiples tile */
  large: boolean
  compact: boolean
}

/** Target bar colour: blue when its multiple is 15 %+ below the peer median (cheap), orange 15 %+ above, else primary. */
/** A multiple at least 15% below / above the peer median reads as cheap / dear. */
export const targetTone = (v: number, median: number | undefined): 'under' | 'over' | 'neutral' =>
  median == null ? 'neutral' : v <= median * 0.85 ? 'under' : v >= median / 0.85 ? 'over' : 'neutral'
export const targetColor = (v: number, median: number | undefined, t: ChartTheme) =>
  ({ under: t.under, over: t.over, neutral: t.accent })[targetTone(v, median)]

export function multipleOption(i: MultipleInput) {
  const { t, label, bars, stats, large, compact } = i
  const fs = large ? 12 : 10 // in-plot value labels; axis text is 12 px everywhere (#60)
  return {
    grid: { left: large && !compact ? 64 : 52, right: large ? 52 : 40, top: large ? 22 : 6, bottom: 22 },
    tooltip: tooltip(t, {
      trigger: 'item',
      formatter: (p: { dataIndex: number }) => `<strong>${bars[p.dataIndex].ticker}</strong>${bars[p.dataIndex].target ? ' (target)' : ''}<br/>${label} <b>${fmtX(bars[p.dataIndex].v)}</b>${stats ? `<br/>Peer median ${fmtX(stats.median)}` : ''}`,
    }),
    xAxis: valueAxis(t, (v) => `${v}x`, { min: 0, axisLabel: { ...axisText(t), hideOverlap: true, formatter: (v: number) => `${v}x` } }),
    yAxis: categoryAxis(t, bars.map((b) => b.ticker), { inverse: true, axisLabel: { ...axisText(t), interval: 0, color: (_v: string, k: number) => (bars[k]?.target ? t.text : t.muted), fontWeight: 'normal' } }),
    series: [{
      id: 'mult', type: 'bar', barCategoryGap: large ? '30%' : '25%',
      data: bars.map((b) => ({ value: b.v, itemStyle: { color: b.target ? targetColor(b.v, stats?.median, t) : t.muted, opacity: b.target ? 1 : 0.5, borderColor: b.target ? t.text : 'transparent', borderWidth: b.target ? 1.5 : 0 } })),
      label: { show: large || bars.length <= 8, position: 'right', formatter: (p: { value: number }) => fmtX(p.value), color: t.muted, opacity: 1, fontSize: fs, fontFamily: FONT },
      markArea: stats ? { silent: true, itemStyle: { color: t.accent, opacity: 0.1 }, data: [[{ xAxis: stats.p25 }, { xAxis: stats.p75 }]] } : undefined,
      markLine: stats ? { symbol: 'none', silent: true, data: [{ xAxis: stats.median, lineStyle: { color: t.text, type: 'dashed', width: 1.5 }, label: { show: large, formatter: `median ${fmtX(stats.median)}`, position: 'start', color: t.text, fontSize: fs, fontFamily: FONT } }] } : undefined,
    }],
  }
}
