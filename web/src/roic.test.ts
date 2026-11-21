import { describe, expect, it } from 'vitest'
import { GAP_WARN, growthCheck } from './roic'

const t = { sustainable_growth: 0.05, reinvestment_rate_3y: 0.4, roic: 0.125 }

describe('growth vs sustainable growth (#118)', () => {
  it('warns only above the 3-point gap', () => {
    expect(GAP_WARN).toBe(0.03)
    expect(growthCheck(t, 0.07)?.warn).toBe(false)
    const w = growthCheck(t, 0.1)
    expect(w?.warn).toBe(true)
    expect(w?.gap).toBeCloseTo(0.05, 9)
    expect(w?.sentence).toMatch(/more reinvestment or higher returns/)
  })
  it('says nothing without a sustainable figure or a forecast', () => {
    expect(growthCheck({ ...t, sustainable_growth: null }, 0.1)).toBeNull()
    expect(growthCheck(t, null)).toBeNull()
    expect(growthCheck(t, Number.NaN)).toBeNull()
  })
})
