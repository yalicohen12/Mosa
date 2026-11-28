import { describe, expect, it } from 'vitest'
import { marketStance } from './reverse'

describe('reverse valuation in words', () => {
  it('higher implied growth, margin, terminal growth or ROE is the market being more optimistic', () => {
    for (const k of ['revenue_growth_y1', 'ebit_margin_target', 'terminal_growth', 'roe_end']) {
      expect(marketStance(k, 15.49)).toBe('more')
      expect(marketStance(k, -3)).toBe('less')
    }
  })
  it('a lower implied discount rate is more optimistic (WACC inverts)', () => {
    expect(marketStance('wacc', -1.2)).toBe('more')
    expect(marketStance('wacc', 0.8)).toBe('less')
  })
  it('a negligible gap is about the same', () => expect(marketStance('wacc', 0.001)).toBe('same'))
})
