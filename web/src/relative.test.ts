import { describe, expect, it } from 'vitest'
import type { FieldBar } from './api/types'
import { axisName, fieldAxisMin, fieldRows, multBars, multHeight, multsFor, pctileText, peerDraftSeed, weightName } from './relative'

describe('peer editor draft', () => {
  const peers = (source: 'default' | 'custom') => ({
    source, stats: {} as never,
    rows: [{ ticker: 'MSFT', name: 'MSFT', price: 1, market_cap: 1, multiples: {} as never, flags: [] }],
    skipped: [{ ticker: 'NEWCO', reason: 'no TTM/annual revenue' }],
  })
  it('keeps skipped tickers of a saved custom set, so the next Apply does not drop them', () => {
    expect(peerDraftSeed(peers('custom'))).toEqual(['MSFT', 'NEWCO'])
  })
  it('does not add skipped default candidates', () => expect(peerDraftSeed(peers('default'))).toEqual(['MSFT']))
})

describe('multBars', () => {
  const row = (ticker: string, pe: number | null) => ({ ticker, name: ticker, price: 1, market_cap: 1, multiples: { pe } as never, flags: [] })
  it('sorts high to low, drops n/m peers and a non-positive target', () => {
    const bars = multBars('X', 20, [row('A', 10), row('B', null), row('C', 30), row('D', -4)], 'pe')
    expect(bars.map((b) => b.ticker)).toEqual(['C', 'X', 'A'])
    expect(bars.filter((b) => b.target)).toHaveLength(1)
    expect(multBars('X', null, [row('A', 10)], 'pe').some((b) => b.target)).toBe(false)
  })
  it('height grows with rows and large is taller', () => {
    expect(multHeight(16, true)).toBeGreaterThan(multHeight(16, false))
    expect(multHeight(0, false)).toBeGreaterThanOrEqual(110)
  })
})

const b = (label: string, kind: FieldBar['kind']): FieldBar => ({ label, kind, low: 1, mid: 2, high: 3 })

describe('fieldRows', () => {
  it('keeps n/m multiples as null rows and orders groups', () => {
    const r = fieldRows([b('Mix with multiples', 'blend'), b('DCF (bear-bull)', 'dcf'), b('P/E (peers)', 'peer'), b('52-week range', 'range52w')])
    expect(r).toHaveLength(1 + 7 + 7 + 1 + 1)
    expect(r[0].kind).toBe('dcf')
    expect(r[1].bar).not.toBeNull()
    expect(r[2]).toMatchObject({ label: 'P/B (peers)', bar: null })
    expect(r[8]).toMatchObject({ label: 'P/E (own history)', kind: 'history', bar: null })
    expect(r.at(-1)!.kind).toBe('blend')
  })
})
describe('football field axis (#173)', () => {
  it('starts at zero for positive ranges and extends below zero when a range is negative', () => {
    const row = (low: number) => ({ label: 'x', kind: 'dcf' as const, bar: { label: 'x', kind: 'dcf' as const, low, mid: low + 10, high: low + 20 } as FieldBar })
    expect(fieldAxisMin([row(5), { label: 'n', kind: 'peer', bar: null }])).toBe(0)
    expect(fieldAxisMin([row(5), row(-12)])).toBe('dataMin')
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
