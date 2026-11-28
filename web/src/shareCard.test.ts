import { describe, expect, it } from 'vitest'
import type { MCResult } from './api/types'
import { contrast } from './charts/kit'
import fixture from './fixtures/mc-result.json'
import { DISCLAIMER } from './legal/disclaimer'
import { breakevenLines, buildCardSvg, CARD_H, CARD_W, fmtChance, PALETTE, SOURCES, wrap } from './shareCard'

const r = fixture as MCResult
const text = (svg: string) => [...new DOMParser().parseFromString(svg, 'image/svg+xml').querySelectorAll('text')].map((t) => t.textContent ?? '').join(' | ')

describe('share card (#24)', () => {
  it('is a well-formed 1200x675 SVG with the key numbers', () => {
    const svg = buildCardSvg({ ticker: 'AAPL', name: 'Apple Inc.', priceDate: 'Nov 20, 2026', model: 'fcff', result: r })
    const doc = new DOMParser().parseFromString(svg, 'image/svg+xml')
    expect(doc.querySelector('parsererror')).toBeNull()
    const root = doc.documentElement
    expect([root.getAttribute('width'), root.getAttribute('height')]).toEqual([String(CARD_W), String(CARD_H)])
    const t = text(svg)
    expect(t).toContain('AAPL · Apple Inc.')
    expect(t).toContain('Price $349.21 · Nov 20, 2026')
    expect(t).toContain('<1%') // P(value > price) of 0.22% is small, not zero
    expect(t).toMatch(/P5 \$107 {2}· {2}P50 \$162 {2}· {2}P95 \$250/)
    expect(t).toContain('100th percentile')
    expect(root.querySelectorAll('rect').length).toBe(1 + r.histogram.counts.length) // background + one bar per bin
  })

  it('carries attribution and the full not-advice notice in the footer', () => {
    const t = text(buildCardSvg({ ticker: 'AAPL', model: 'fcff', result: r }))
    expect(t).toContain(SOURCES)
    expect(t).toContain('Made with Mosa')
    expect(t.replace(/ \| /g, ' ')).toContain(DISCLAIMER)
    expect(wrap(DISCLAIMER, 155).length).toBeLessThanOrEqual(2) // the notice must fit in its two footer lines
  })

  it('marks a price beyond the simulated range instead of drawing it off the card', () => {
    const t = text(buildCardSvg({ ticker: 'AAPL', model: 'fcff', result: r }))
    expect(t).toContain('price $349 → beyond range')
  })

  it('escapes names and states the model', () => {
    const svg = buildCardSvg({ ticker: 'JPM', name: 'J<P> & Co "x"', model: 'ri', result: r })
    expect(new DOMParser().parseFromString(svg, 'image/svg+xml').querySelector('parsererror')).toBeNull()
    expect(text(svg)).toContain('J<P> & Co "x"')
    expect(text(svg)).toContain('residual-income')
  })

  it('never rounds a real chance to 0% or 100%', () => {
    expect([fmtChance(0), fmtChance(0.0022), fmtChance(0.41), fmtChance(0.998), fmtChance(1)]).toEqual(['0%', '<1%', '41%', '>99%', '100%'])
  })

  it('lists at most two solved break-evens', () => {
    const be = { revenue_growth_y1: { solved: true, implied: 0.182, current: 0.09 }, wacc: { solved: false, implied: null, current: 0.1, reason: 'x' },
      ebit_margin_target: { solved: true, implied: 0.5, current: 0.3 }, terminal_growth: { solved: true, implied: 0.04, current: 0.03 } }
    expect(breakevenLines({ ...r, breakeven: be })).toEqual([
      'Price implies year-1 growth of 18.2% (author: 9.0%)', 'Price implies target EBIT margin of 50.0% (author: 30.0%)'])
    expect(breakevenLines({ ...r, breakeven: null })).toEqual([])
  })

  it('keeps text legible in light and dark', () => {
    for (const p of Object.values(PALETTE)) {
      for (const c of [p.fg, p.muted, p.price, p.median]) expect(contrast(c, p.bg)).toBeGreaterThanOrEqual(4.5)
    }
  })
})
