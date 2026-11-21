// Shareable Monte Carlo valuation card (#24): a self-contained 1200x675 SVG built from a run's result, plus a PNG
// rendering of it. Pure and client-side: no server round trip, no chart library, the same output in tests and browsers.
import type { MCResult, MCVarName, ReverseSolve } from './api/types'
import { fmtPct, fmtUsd, fmtX } from './format'
import { DISCLAIMER } from './legal/disclaimer'
import { MC_VARS } from './mc'

export const CARD_W = 1200
export const CARD_H = 675
export type CardTheme = 'light' | 'dark'

export interface CardInput {
  ticker: string
  name?: string | null
  /** e.g. "Nov 20, 2026": the price date shown next to the price */
  priceDate?: string | null
  model: 'fcff' | 'ri'
  result: MCResult
}

/** Colours chosen for >= 4.5:1 text contrast on each background (checked in shareCard.test.ts). */
export const PALETTE: Record<CardTheme, { bg: string; fg: string; muted: string; bar: string; price: string; median: string; rule: string }> = {
  light: { bg: '#ffffff', fg: '#16181b', muted: '#565c63', bar: '#8fb9b2', price: '#a3401a', median: '#0f5d52', rule: '#d9dde1' },
  dark: { bg: '#121417', fg: '#f1f3f5', muted: '#a9b0b8', bar: '#3f7d74', price: '#f39a6b', median: '#7fd1c4', rule: '#2c3138' },
}

export const SOURCES = 'Data: SEC EDGAR (fundamentals), Yahoo Finance (prices, delayed), FRED (rates), Aswath Damodaran, NYU Stern (industry data).'

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

/** Greedy word wrap by an average glyph width; good enough for a fixed font size on a fixed-width card. */
export function wrap(text: string, maxChars: number): string[] {
  const lines: string[] = []
  let line = ''
  for (const w of text.split(/\s+/)) {
    if (line && (line + ' ' + w).length > maxChars) { lines.push(line); line = w } else { line = line ? `${line} ${w}` : w }
  }
  if (line) lines.push(line)
  return lines
}

/** A probability as a whole percent, never rounding a small but real chance to "0%" or a near-certainty to "100%". */
export const fmtChance = (p: number) => (p > 0 && p < 0.005 ? '<1%' : p < 1 && p > 0.995 ? '>99%' : fmtPct(p, 0))

const fmtU = (v: number, name: MCVarName) => (MC_VARS[name]?.unit === 'x' ? fmtX(v) : fmtPct(v))

/** Up to two solved break-evens, as "Price implies year-1 growth of 18.2% (author: 9.0%)". */
export function breakevenLines(r: MCResult, max = 2): string[] {
  if (!r.breakeven) return []
  return (Object.entries(r.breakeven) as [MCVarName, ReverseSolve][])
    .filter(([, s]) => s.solved && s.implied != null)
    .slice(0, max)
    .map(([k, s]) => `Price implies ${MC_VARS[k]?.phrase ?? k} of ${fmtU(s.implied as number, k)} (author: ${fmtU(s.current, k)})`)
}

function histogram(r: MCResult, x0: number, y0: number, w: number, h: number, c: (typeof PALETTE)[CardTheme]): string {
  const { edges, counts } = r.histogram
  if (!counts.length || edges.length < 2) return ''
  const lo = edges[0], hi = edges[edges.length - 1]
  const span = hi - lo || 1
  const max = Math.max(...counts, 1)
  const sx = (v: number) => x0 + ((v - lo) / span) * w
  const bw = w / counts.length
  const bars = counts.map((n, i) => {
    const bh = (n / max) * (h - 34)
    return `<rect x="${(x0 + i * bw + 1).toFixed(1)}" y="${(y0 + h - bh).toFixed(1)}" width="${Math.max(bw - 2, 1).toFixed(1)}" height="${bh.toFixed(1)}" fill="${c.bar}"/>`
  }).join('')
  const med = r.percentiles.p50
  const mx = sx(Math.min(Math.max(med, lo), hi))
  const clear = 120 // px kept free around the median label for the range-end labels
  const axis = `<line x1="${x0}" y1="${y0 + h}" x2="${x0 + w}" y2="${y0 + h}" stroke="${c.rule}" stroke-width="2"/>` +
    (mx - x0 > clear ? `<text x="${x0}" y="${y0 + h + 26}" font-size="18" fill="${c.muted}">${esc(fmtUsd(lo, 0))}</text>` : '') +
    (x0 + w - mx > clear ? `<text x="${x0 + w}" y="${y0 + h + 26}" font-size="18" fill="${c.muted}" text-anchor="end">${esc(fmtUsd(hi, 0))}</text>` : '')
  // the median label sits under the axis and the price label above the bars, so the two never collide when they are close
  const median = `<line x1="${mx.toFixed(1)}" y1="${y0 + 44}" x2="${mx.toFixed(1)}" y2="${y0 + h}" stroke="${c.median}" stroke-width="3" stroke-dasharray="8 6"/>` +
    `<text x="${mx.toFixed(1)}" y="${y0 + h + 26}" font-size="18" fill="${c.median}" text-anchor="middle">median ${esc(fmtUsd(med, 0))}</text>`
  let price = ''
  if (r.price != null) {
    const off = r.price > hi ? 'right' : r.price < lo ? 'left' : null
    const px = sx(Math.min(Math.max(r.price, lo), hi))
    const label = off ? `price ${fmtUsd(r.price, 0)} ${off === 'right' ? '→ beyond range' : '← beyond range'}` : `price ${fmtUsd(r.price, 0)}`
    const anchor = px > x0 + w - 140 ? 'end' : px < x0 + 140 ? 'start' : 'middle'
    price = `<line x1="${px.toFixed(1)}" y1="${y0 + 44}" x2="${px.toFixed(1)}" y2="${y0 + h}" stroke="${c.price}" stroke-width="4"/>` +
      `<text x="${px.toFixed(1)}" y="${y0 + 38}" font-size="18" font-weight="600" fill="${c.price}" text-anchor="${anchor}">${esc(label)}</text>`
  }
  return bars + axis + median + price
}

/** The card as a standalone SVG document string. */
export function buildCardSvg(input: CardInput, theme: CardTheme = 'light'): string {
  const c = PALETTE[theme]
  const r = input.result
  const font = "font-family=\"Inter, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif\""
  const title = `${input.ticker}${input.name ? ` · ${input.name}` : ''}`
  const priceLine = r.price != null ? `Price ${fmtUsd(r.price)}${input.priceDate ? ` · ${input.priceDate}` : ''}` : 'No market price'
  const pAbove = r.prob_above_price
  const t = (x: number, y: number, size: number, fill: string, text: string, extra = '') =>
    `<text x="${x}" y="${y}" font-size="${size}" fill="${fill}"${extra ? ' ' + extra : ''}>${esc(text)}</text>`
  const stats = [
    t(60, 186, 22, c.muted, 'Chance value exceeds price'),
    t(60, 262, 84, c.fg, pAbove != null ? fmtChance(pAbove) : '–', 'font-weight="700"'),
    t(60, 300, 20, c.muted, `of ${r.n.toLocaleString('en-US')} simulated values`),
    t(60, 360, 22, c.muted, 'Value per share'),
    t(60, 396, 26, c.fg, `P5 ${fmtUsd(r.percentiles.p5, 0)}  ·  P50 ${fmtUsd(r.percentiles.p50, 0)}  ·  P95 ${fmtUsd(r.percentiles.p95, 0)}`, 'font-weight="600"'),
    r.price_percentile != null ? t(60, 436, 20, c.muted, `The price sits at the ${Math.round(r.price_percentile * 100)}th percentile of these values`) : '',
  ].join('')
  const be = breakevenLines(r)
  const breakevens = be.length
    ? t(60, 478, 20, c.muted, 'What the price implies, one assumption at a time') + be.map((l, i) => t(60, 508 + i * 28, 22, c.fg, l)).join('')
    : ''
  const model = input.model === 'ri' ? 'residual-income' : 'FCFF DCF'
  const footer = [
    `<line x1="60" y1="566" x2="${CARD_W - 60}" y2="566" stroke="${c.rule}" stroke-width="2"/>`,
    t(60, 590, 15, c.fg, `Made with Mosa · Monte Carlo of a ${model} under the author's assumptions (n = ${r.n.toLocaleString('en-US')}, seed ${r.seed})`),
    t(60, 611, 14, c.muted, SOURCES),
    ...wrap(DISCLAIMER, 155).slice(0, 2).map((l, i) => t(60, 634 + i * 19, 14, c.muted, l)),
  ].join('')
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${CARD_W}" height="${CARD_H}" viewBox="0 0 ${CARD_W} ${CARD_H}" ${font} role="img" aria-label="${esc(`${title}: Monte Carlo valuation card`)}">` +
    `<rect width="${CARD_W}" height="${CARD_H}" fill="${c.bg}"/>` +
    t(60, 84, 44, c.fg, title.length > 48 ? title.slice(0, 47) + '…' : title, 'font-weight="700"') +
    t(CARD_W - 60, 84, 24, c.muted, priceLine, 'text-anchor="end"') +
    t(60, 120, 20, c.muted, 'Distribution of value per share under uncertain inputs') +
    stats +
    histogram(r, 640, 150, 500, 300, c) +
    breakevens + footer + '</svg>'
}

/** Render the SVG to a PNG blob at `scale` (2 = crisp on high-density screens and in newsletters). */
export async function svgToPng(svg: string, scale = 2): Promise<Blob> {
  const url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }))
  try {
    const img = new Image()
    img.decoding = 'async'
    await new Promise<void>((ok, fail) => { img.onload = () => ok(); img.onerror = () => fail(new Error('could not render the card')); img.src = url })
    const canvas = document.createElement('canvas')
    canvas.width = CARD_W * scale
    canvas.height = CARD_H * scale
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('canvas is not available')
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    return await new Promise<Blob>((ok, fail) => canvas.toBlob((b) => (b ? ok(b) : fail(new Error('PNG encoding failed'))), 'image/png'))
  } finally {
    URL.revokeObjectURL(url)
  }
}
