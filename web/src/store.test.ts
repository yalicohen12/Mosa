import { beforeEach, describe, expect, it } from 'vitest'
import type { CompanyReady, ScenarioSet } from './api/types'
import fixture from './fixtures/company.json'
import { loadSaved, MAX_DRAFTS, useAssumptions } from './store'

const co = fixture as unknown as CompanyReady
const defs = co.default_assumptions
/** The same defaults as a new object (a refetch), with the base WACC moved. */
const refetched = (wacc: number): ScenarioSet => ({ ...defs, base: { ...defs.base, risk_free: wacc } })
const st = () => useAssumptions.getState()

describe('assumption drafts (#92)', () => {
  beforeEach(() => { localStorage.clear(); useAssumptions.setState({ ticker: null, defaults: null, assumptions: null }) })

  it('a refetch of the same ticker keeps edits and rebases untouched fields', () => {
    st().init('AAPL', defs)
    st().set('tax_rate', 0.19)
    const next = refetched(0.051)
    st().init('AAPL', next)
    expect(st().assumptions?.tax_rate).toBe(0.19)
    expect(st().assumptions?.risk_free).toBe(0.051)
    expect(st().defaults).toBe(next)
    expect(st().scenario).toBe('custom')
  })

  it('a saved draft keeps only the edited fields, so new server defaults still apply on revisit', () => {
    st().init('AAPL', defs)
    st().set('tax_rate', 0.19)
    expect(loadSaved('fcff', 'AAPL')?.diff).toEqual({ tax_rate: 0.19 })
    useAssumptions.setState({ ticker: null, defaults: null, assumptions: null }) // reload
    st().init('AAPL', refetched(0.051))
    expect(st().assumptions?.tax_rate).toBe(0.19)
    expect(st().assumptions?.risk_free).toBe(0.051)
  })

  it('a legacy full-copy draft that was only a scenario pick takes the new defaults', () => {
    localStorage.setItem('mosa:assumptions:fcff:AAPL', JSON.stringify({ scenario: 'base', origin: 'base', assumptions: { ...defs.base, risk_free: 0.01 } }))
    st().init('AAPL', defs)
    expect(st().assumptions).toEqual(defs.base)
  })

  it('reset removes the draft from storage', () => {
    st().init('AAPL', defs)
    st().set('tax_rate', 0.19)
    st().reset()
    expect(localStorage.getItem('mosa:assumptions:fcff:AAPL')).toBeNull()
  })

  it(`keeps at most ${MAX_DRAFTS} drafts, dropping the oldest`, () => {
    for (let i = 0; i <= MAX_DRAFTS; i++) {
      useAssumptions.setState({ ticker: null, defaults: null, assumptions: null })
      st().init(`T${i}`, defs)
      st().set('tax_rate', 0.19)
    }
    expect(localStorage.getItem('mosa:assumptions:fcff:T0')).toBeNull()
    expect(localStorage.getItem(`mosa:assumptions:fcff:T${MAX_DRAFTS}`)).not.toBeNull()
  })
})
