// Shared, pure chart building blocks: motion, axes, tooltip, number formats, label de-collision.
// Colours always come from the ChartTheme (CSS tokens); nothing here touches the DOM.
import { DUR, EASE } from '../motion/tokens'
import type { ChartTheme } from '../theme'
import { bandOfUpside } from '../verdictConfig'

export const FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
const MINUS = '−'

/** Merge-mode update animation (plan 06 6): marks tween from where they are; no entrance animation; off under reduced motion. */
export const chartMotion = (reduce: boolean) =>
  reduce
    ? { animation: false }
    : { animation: true, animationDuration: 0, animationDurationUpdate: DUR.chart, animationEasingUpdate: EASE.chart, animationThreshold: 4000 }

/** `$` axis tick: integers, 1 decimal for small steps, k for thousands, true minus. */
export const fmtAxisUsd = (v: number) => {
  const a = Math.abs(v), s = v < 0 ? MINUS : ''
  return a >= 1000 ? `${s}$${(a / 1000).toFixed(a % 1000 ? 1 : 0)}k` : `${s}$${Number.isInteger(a) ? a : a.toFixed(1)}`
}
export const fmtAxisPct = (v: number) => `${v < 0 ? MINUS : ''}${Math.round(Math.abs(v) * 100)}%`

/** Round [lo, hi] outwards to a 1/2/2.5/5 x 10^n grid of about `n` intervals, so ticks read as round numbers. */
export function niceBounds(lo: number, hi: number, n = 4) {
  if (!(hi > lo)) { hi = lo + 1 }
  const raw = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(raw)), r = raw / mag
  const step = (r <= 1 ? 1 : r <= 2 ? 2 : r <= 2.5 ? 2.5 : r <= 5 ? 5 : 10) * mag
  return { min: Math.floor(lo / step) * step, max: Math.ceil(hi / step) * step, step }
}

/** Vertical nudges (px) so labels on nearby reference lines do not overlap: pushes lower labels down to keep `gap`. */
export function spreadLabels(pos: number[], gap: number): number[] {
  const order = pos.map((p, i) => [p, i] as const).sort((a, b) => a[0] - b[0])
  const out = new Array<number>(pos.length)
  let prev = -Infinity
  for (const [p, i] of order) { const y = Math.max(p, prev + gap); out[i] = y - p; prev = y }
  return out
}

/** Valuation colour for a value against the price: blue when cheap (>= +15 %), orange when dear (<= -15 %), neutral between. */
export const valueColor = (value: number, price: number | null | undefined, t: ChartTheme) => {
  if (!price) return t.muted
  const b = bandOfUpside(value / price - 1) // same bands as the verdict (verdictConfig)
  return b === 'under' ? t.under : b === 'over' ? t.over : t.muted
}

// ---- colour contrast (WCAG 2.x relative luminance) --------------------------------------------------------------------

const parseHex = (c: string): [number, number, number] | null => {
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(c.trim())
  if (!m) return null
  const h = m[1].length === 3 ? [...m[1]].map((x) => x + x).join('') : m[1]
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number]
}
const toHex = (rgb: number[]) => `#${rgb.map((v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, '0')).join('')}`
const lum = ([r, g, b]: [number, number, number]) => {
  const f = (v: number) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4 }
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
}
/** WCAG contrast ratio of two hex colours (1..21); 1 when either is not a hex colour. */
export function contrast(a: string, b: string): number {
  const x = parseHex(a), y = parseHex(b)
  if (!x || !y) return 1
  const [hi, lo] = [lum(x), lum(y)].sort((p, q) => q - p)
  return (hi + 0.05) / (lo + 0.05)
}
/** Linear RGB mix of two hex colours (k = 0 -> a, 1 -> b), as ECharts interpolates a visualMap colour ramp. */
export function mixHex(a: string, b: string, k: number): string {
  const x = parseHex(a), y = parseHex(b)
  if (!x || !y) return b
  return toHex(x.map((v, i) => v + (y[i] - v) * k))
}
/** Text colour for a label drawn on `bg` (#78): the preferred text colour when it reaches `min` contrast (4.5:1 for
 *  normal text), otherwise black or white, whichever contrasts more. Keeps heatmap labels legible on any ramp colour. */
export function onColor(bg: string, preferred: string, min = 4.5): string {
  if (!parseHex(bg) || contrast(bg, preferred) >= min) return preferred
  return contrast(bg, '#000000') >= contrast(bg, '#ffffff') ? '#000000' : '#ffffff'
}

export const axisText = (t: ChartTheme, fontSize = 12) => ({ color: t.muted, fontSize, fontFamily: FONT })
export const valueAxis = (t: ChartTheme, formatter: (v: number) => string, o: object = {}) => ({
  type: 'value', splitNumber: 4, axisLine: { show: false }, axisTick: { show: false },
  axisLabel: { ...axisText(t), formatter }, splitLine: { lineStyle: { color: t.border, opacity: 0.45, width: 1 } }, ...o,
})
export const categoryAxis = (t: ChartTheme, data: (string | number)[], o: object = {}) => ({
  type: 'category', data, axisLine: { lineStyle: { color: t.border } }, axisTick: { show: false }, axisLabel: axisText(t), ...o,
})

/** HTML tooltip that stays inside the chart (`confine`), uses the surface tokens and tabular figures. */
export const tooltip = (t: ChartTheme, o: object = {}) => ({
  confine: true, transitionDuration: 0.1, backgroundColor: t.surface, borderColor: t.border, borderWidth: 1, padding: [6, 10],
  textStyle: { color: t.text, fontSize: 12, fontFamily: FONT },
  extraCssText: 'font-variant-numeric: tabular-nums; border-radius: 8px; box-shadow: 0 4px 16px rgb(0 0 0 / .14);', ...o,
})

/** A horizontal/vertical reference line with a right-gutter (desktop) or inside (compact) label. */
export const refLine = (axis: 'xAxis' | 'yAxis', v: number, text: string, color: string, style: 'solid' | 'dashed' | 'dotted', o: { width?: number; position?: string; dy?: number; name?: string } = {}) => ({
  [axis]: v, name: o.name ?? text,
  lineStyle: { color, type: style, width: o.width ?? (style === 'solid' ? 1.5 : 1) },
  label: { show: true, formatter: text, color, fontSize: 11, fontFamily: FONT, position: o.position ?? 'end', offset: [0, o.dy ?? 0] },
})
