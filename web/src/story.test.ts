import { describe, expect, it } from 'vitest'
import type { CompanyReady, HistoryRow, ValuationResult } from './api/types'
import company from './fixtures/company.json'
import valuation from './fixtures/valuation.json'
import { impliedStory, marginHistory, revenueCagr } from './story'

const co = company as unknown as CompanyReady
const v = valuation as unknown as ValuationResult
const row = (label: string, revenue: number | null, m: number | null): HistoryRow => ({ label, revenue, ebit_margin: m, fcf: null, capex_pct: null, da_pct: null })

describe('market-implied story (#12)', () => {
  it('AAPL fixture: at most two sentences, the largest gaps first, each comparing with history', () => {
    const lines = impliedStory(v.price, v.reverse, co.history, v.wacc)
    expect(lines.length).toBe(2)
    // margin gap 65.7% vs 30.7% (35 pt of 180) and growth 22.5% vs 4.6% (18 pt of 90) beat WACC 6.4% vs 9.6% (3 pt of 22)
    expect(lines.map((l) => l.key)).toEqual(['growth', 'margin'])
    expect(lines[0].text).toMatch(/implies revenue growth of 22\.5% next year; over the last 3 years revenue grew 1\.8% a year\.$/)
    expect(lines[1].text).toMatch(/implies a long-run operating margin of 65\.7%; the last 5 years averaged 30\.7% \(between 29\.7% and 32\.0%\)\.$/)
  })
  it('unsolved reverse variables are left out, not shown as errors', () => {
    const reverse = { revenue_growth_y1: { solved: false, implied: null, current: 0.07, reason: 'no solution' } }
    expect(impliedStory(100, reverse, co.history, 0.09)).toEqual([])
  })
  it('negative growth and short or missing history', () => {
    const h = [row('FY2024', 120, 0.1), row('FY2025', 100, 0.08), row('TTM', 99, 0.08)]
    expect(revenueCagr(h)?.rate).toBeCloseTo(-1 / 6, 6) // one year back only, TTM ignored
    expect(revenueCagr([row('FY2025', 100, 0.1)])).toBeNull()
    expect(marginHistory([])).toBeNull()
    const lines = impliedStory(50, { revenue_growth_y1: { solved: true, implied: -0.05, current: 0.02 } }, h)
    expect(lines[0].text).toContain('over the last year revenue grew −16.7% a year')
    expect(impliedStory(null, v.reverse, co.history)).toEqual([])
    expect(impliedStory(50, null, co.history)).toEqual([])
  })
})
