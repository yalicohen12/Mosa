import { describe, expect, it } from 'vitest'
import { toNotes } from './dataQuality'
import { mcStory, reverseStory, type ReverseRow } from './narrative'

const rows: ReverseRow[] = [
  { key: 'revenue_growth_y1', label: 'Revenue growth, year 1', implied: 0.305, current: 0.15 },
  { key: 'ebit_margin_target', label: 'Target EBIT margin', implied: null, current: 0.42, note: 'price is above value even at target margin 60.0%' },
  { key: 'wacc', label: 'WACC', implied: 0.0973, current: 0.1199 },
]

describe('reverseStory (#56)', () => {
  it('leads with the first solvable assumption and says who is more optimistic', () => {
    expect(reverseStory(304.41, rows)).toBe('On its own, the $304.41 price implies revenue growth, year 1 of 30.5% against your 15.0%, so the market is more optimistic than you on this.')
  })
  it('reads a lower implied WACC as the market being more optimistic, and keeps the acronym', () => {
    const s = reverseStory(100, [rows[2]])
    expect(s).toContain('implies WACC of 9.7% against your 12.0%')
    expect(s).toContain('market is more optimistic')
  })
  it('explains when nothing solves, quoting the engine reason', () => {
    expect(reverseStory(100, [rows[1]])).toBe('No single assumption within its allowed range reproduces the $100.00 price (for example, price is above value even at target margin 60.0%); closing the gap takes several changes at once.')
  })
  it('handles no solvable rows without a reason, an empty list and a missing price', () => {
    expect(reverseStory(50, [{ key: 'wacc', label: 'WACC', implied: null, current: 0.1 }])).toMatch(/^No single assumption .* closing the gap/)
    expect(reverseStory(50, [])).toBe('No reverse solve is available for the $50.00 price.')
    expect(reverseStory(null, rows)).toBeNull()
  })
  it('says "about what you assume" when implied equals current', () => {
    expect(reverseStory(10, [{ key: 'revenue_growth_y1', label: 'Revenue growth, year 1', implied: 0.1501, current: 0.15 }])).toContain('about what you assume')
  })
})

describe('mcStory (#56)', () => {
  it('states the odds and the bad case below the price', () => {
    expect(mcStory({ n: 10000, prob_above_price: 0.41, price: 485, percentiles: { p10: 303 } }))
      .toBe('Under your ranges, value came out above the $485.00 price in 41% of 10,000 simulations. In a bad case (the 10th percentile) value is $303.00, 38% below the price.')
  })
  it('notes when even the bad case is above the price, and is silent without a price', () => {
    expect(mcStory({ n: 1000, prob_above_price: 0.97, price: 50, percentiles: { p10: 60 } })).toContain('Even a bad case')
    expect(mcStory({ n: 1000, prob_above_price: null, price: null, percentiles: { p10: 60 } })).toBeNull()
  })
})

describe('data notes in plain language (#56)', () => {
  it('adds why it matters and the affected outputs, keeping the company-specific message', () => {
    const [n] = toNotes([{ field: 'da', severity: 'warn', msg: 'only Depreciation found; intangible amortization missing' }])
    expect(n.label).toBe('Depreciation & amortisation')
    expect(n.msg).toContain('intangible amortization missing')
    expect(n.why).toMatch(/cash flow/)
    expect(n.affects).toEqual(['free cash flow', 'EV/EBITDA'])
  })
  it('covers TTM flags by prefix and leaves unknown fields without invented copy', () => {
    expect(toNotes([{ field: 'ttm_da_from_fy', severity: 'warn', msg: 'x' }])[0].affects).toBeDefined()
    expect(toNotes([{ field: 'something_new', severity: 'info', msg: 'x' }])[0].why).toBeUndefined()
  })
})
