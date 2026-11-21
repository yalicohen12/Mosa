import { afterEach, describe, expect, it } from 'vitest'
import { fairZone } from './gauge'
import { parseThresholds } from './thresholds'
import { verdictOf } from './verdict'
import { bandOfMos, bandOfUpside, DEFAULT_MOS_OVERVALUED, DEFAULT_MOS_UNDERVALUED, setThresholds } from './verdictConfig'

afterEach(() => setThresholds(DEFAULT_MOS_UNDERVALUED, DEFAULT_MOS_OVERVALUED, false))

describe('user verdict thresholds (#112)', () => {
  it('defaults to ±20% margin of safety', () => {
    expect(bandOfMos(0.2)).toBe('under')
    expect(bandOfMos(0.19)).toBe('fair')
    expect(bandOfMos(-0.2)).toBe('over')
  })
  it('custom thresholds move the verdict, the value colours and the gauge fair zone together', () => {
    setThresholds(0.3, -0.1, true)
    expect(verdictOf(70, 100).kind).toBe('under')      // MoS 30%
    expect(verdictOf(75, 100).kind).toBe('fair')       // MoS 25%: Undervalued under the defaults, Fair now
    expect(verdictOf(111, 100).kind).toBe('over')      // MoS -11%
    expect(bandOfUpside(0.4)).toBe('fair')             // +40% upside = 28.6% MoS
    const [lo, hi] = fairZone(100)
    expect(lo).toBeCloseTo(70, 9)
    expect(hi).toBeCloseTo(110, 9)
  })
  it('validates the form input as percentages', () => {
    expect(parseThresholds('25', '-10')).toEqual({ ok: true, under: 0.25, over: -0.1 })
    expect(parseThresholds('10', '10').ok).toBe(false)     // overvalued must be <= 0
    expect(parseThresholds('0', '0').ok).toBe(false)       // empty Fair band
    expect(parseThresholds('95', '-20').ok).toBe(false)    // above 90%
    expect(parseThresholds('', '-20').ok).toBe(false)
    expect(parseThresholds('abc', '-20').ok).toBe(false)
  })
})
