import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { ValuationResult } from './api/types'
import { EarningsPowerCard } from './components/EarningsPower'
import { epvSentence } from './epv'
import valuation from './fixtures/valuation.json'

afterEach(cleanup)

const base = valuation as unknown as ValuationResult
const withEpv = (eps: number, price: number | null, vps = 180): ValuationResult => ({
  ...base, value_per_share: vps, price,
  epv: { norm_margin: 0.3, nopat_norm: 100000, epv_firm: 1500000, epv_per_share: eps, growth_value_per_share: vps - eps,
         price_growth_share: price == null ? null : (price - eps) / price },
})

describe('earnings-power value (#87)', () => {
  it('says how much of the price pays for growth', () => {
    expect(epvSentence(withEpv(90, 300))).toContain('about 70% of the price pays for growth')
    expect(epvSentence(withEpv(90, 300))).toContain('$90.00 a share')
  })
  it('handles a price below the no-growth value and EPV below net debt', () => {
    expect(epvSentence(withEpv(120, 100))).toContain('you pay nothing for growth')
    expect(epvSentence(withEpv(-5, 50))).toContain('whole $50.00 price is a bet on growth')
  })
  it('renders nothing without an EPV block', () => {
    const { container } = render(<EarningsPowerCard result={{ ...base, epv: null }} />)
    expect(container.textContent).toBe('')
  })
  it('renders the card with its sentence', () => {
    render(<EarningsPowerCard result={withEpv(90, 300)} />)
    expect(screen.getByText(/pays for growth/)).toBeTruthy()
  })
})
