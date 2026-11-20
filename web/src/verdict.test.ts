import { describe, expect, it } from 'vitest'
import { mosClass, upsideClass } from './format'
import { explain, verdictOf } from './verdict'

describe('verdictOf thresholds (MoS = 1 - price/value)', () => {
  const k = (price: number) => verdictOf(price, 100).kind
  it('is inclusive at +/-20%', () => {
    expect(k(80)).toBe('under') // MoS exactly +20% (float noise must not flip it)
    expect(k(120)).toBe('over') // MoS exactly -20%
  })
  it('is Fair just inside the band', () => {
    expect(k(80.01)).toBe('fair')
    expect(k(119.99)).toBe('fair')
    expect(k(100)).toBe('fair')
  })
  it('is Undervalued / Overvalued beyond it', () => {
    expect(k(50)).toBe('under')
    expect(k(300)).toBe('over')
  })
  it('reports MoS and upside', () => {
    const v = verdictOf(50, 100)
    expect(v.mos).toBeCloseTo(0.5); expect(v.upside).toBeCloseTo(1)
  })
  it('has no verdict without a positive value', () => {
    expect(verdictOf(10, -5).kind).toBe('nm')
    expect(verdictOf(10, undefined).kind).toBe('nm')
  })
})

describe('reliability', () => {
  it('low keeps the verdict and carries the caveat', () => {
    const v = verdictOf(50, 100, { level: 'low', reasons: ['thin history'] })
    expect(v).toMatchObject({ kind: 'under', low: true, reasons: ['thin history'] })
  })
  it('unusable gives no verdict and no numbers, only the reasons', () => {
    const v = verdictOf(50, 100, { level: 'unusable', reasons: ['negative equity'] })
    expect(v).toEqual({ kind: 'nm', mos: null, upside: null, low: false, reasons: ['negative equity'] })
  })
  it('ok adds nothing', () => expect(verdictOf(50, 100, { level: 'ok', reasons: ['x'] })).toMatchObject({ low: false, reasons: [] }))
})

describe('explain', () => {
  const impl = { noun: 'year-one revenue growth', implied: 0.2, current: 0.09 }
  it('premium with the market-implied clause', () => {
    expect(explain(347.86, 199.63, 'our base value', impl)).toBe('At $347.86 the price is 74% above our base value of $199.63; the market is pricing in about 20% year-one revenue growth vs our 9%.')
  })
  it('discount, user value, no reverse solve', () => {
    expect(explain(75, 100, 'your value')).toBe('At $75.00 the price is 25% below your value of $100.00.')
    expect(explain(75, 100, 'your value', impl)).toContain('vs your 9%')
  })
  it('about equal', () => expect(explain(100.4, 100, 'our base value')).toContain('about equal to'))
})

describe('value colours use the verdict bands', () => {
  const tone = { under: 'text-undervalued', fair: '', over: 'text-overvalued' } as const
  it('upside and MoS colours agree with the verdict at every price', () => {
    for (let price = 50; price <= 200; price += 0.5) {
      const v = verdictOf(price, 100)
      if (v.kind === 'nm') continue
      expect(upsideClass(v.upside)).toBe(tone[v.kind])
      expect(mosClass(v.mos)).toBe(tone[v.kind])
    }
  })
  it('+20% upside is Fair and uncoloured (was blue at the old 15% line)', () => {
    expect(verdictOf(100, 120).kind).toBe('fair')
    expect(upsideClass(0.2)).toBe('')
  })
})
