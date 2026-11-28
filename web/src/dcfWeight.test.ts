import { describe, expect, it } from 'vitest'
import { DEFAULT_DCF_WEIGHT, isWeightFallback, useDcfWeights } from './dcfWeight'

describe('DCF weight in the relative mix', () => {
  it('is kept per ticker outside the tab', () => {
    const s = () => useDcfWeights.getState()
    expect(s().byTicker.AAPL ?? DEFAULT_DCF_WEIGHT).toBe(0.5)
    s().set('AAPL', 0.8)
    s().set('MSFT', 0.2)
    expect(s().byTicker).toMatchObject({ AAPL: 0.8, MSFT: 0.2 })
  })
  it('flags a fallback only when one side is missing, never for a stale response while dragging', () => {
    expect(isWeightFallback(0.45, 0.5, false)).toBe(false) // response for an older slider position
    expect(isWeightFallback(1, 0.5, true)).toBe(false) // still fetching
    expect(isWeightFallback(1, 0.5, false)).toBe(true) // relative side unavailable
    expect(isWeightFallback(0, 0.5, false)).toBe(true) // DCF side unavailable
    expect(isWeightFallback(1, 1, false)).toBe(false)
  })
})
