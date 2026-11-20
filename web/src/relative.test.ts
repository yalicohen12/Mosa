import { describe, expect, it } from 'vitest'
import type { FieldBar } from './api/types'
import { axisName, fieldRows, multsFor, pctileText, weightName } from './relative'

const b = (label: string, kind: FieldBar['kind']): FieldBar => ({ label, kind, low: 1, mid: 2, high: 3 })

describe('fieldRows', () => {
  it('keeps n/m multiples as null rows and orders groups', () => {
    const r = fieldRows([b('Blended value', 'blend'), b('DCF (bear-bull)', 'dcf'), b('P/E (peers)', 'peer'), b('52-week range', 'range52w')])
    expect(r).toHaveLength(1 + 7 + 7 + 1 + 1)
    expect(r[0].kind).toBe('dcf')
    expect(r[1].bar).not.toBeNull()
    expect(r[2]).toMatchObject({ label: 'P/B (peers)', bar: null })
    expect(r[8]).toMatchObject({ label: 'P/E (own history)', kind: 'history', bar: null })
    expect(r.at(-1)!.kind).toBe('blend')
  })
})
describe('wording by model', () => {
  it('financials say residual income / RI, not DCF, and the axis label stays short', () => {
    const bars = [b('DCF (bear-bull)', 'dcf')]
    const ri = fieldRows(bars, multsFor(true), true)[0], fcff = fieldRows(bars)[0]
    expect(ri.label).toBe('Residual income (bear–bull)')
    expect(axisName(ri, true)).toBe('Residual income')
    expect(fcff.label).toBe('DCF (bear–bull)')
    expect([weightName(true), weightName(false)]).toEqual(['RI', 'DCF'])
  })
})
describe('pctileText', () => {
  it('formats', () => {
    expect(pctileText(1)).toBe('at its 10y high')
    expect(pctileText(0.756)).toBe('76th pct')
    expect(pctileText(null)).toBe('–')
  })
})
