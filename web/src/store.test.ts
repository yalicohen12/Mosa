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

  it('resetting the horizon keeps a custom growth path the same length (#90)', () => {
    st().init('AAPL', defs)
    st().set('growth_path', Array(10).fill(0.05))
    st().set('horizon_years', 7)
    expect(st().assumptions?.growth_path).toHaveLength(7)
    st().resetField('horizon_years')
    expect(st().assumptions?.horizon_years).toBe(10)
    expect(st().assumptions?.growth_path).toHaveLength(10)
  })

  it('resetting converge years never exceeds the current horizon (#90)', () => {
    st().init('AAPL', defs)
    st().set('horizon_years', 3)
    st().resetField('margin_converge_years') // default 5 > horizon 3
    expect(st().assumptions?.margin_converge_years).toBe(3)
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

describe('applyPatch (#98)', () => {
  beforeEach(() => { localStorage.clear(); useAssumptions.setState({ ticker: null, defaults: null, assumptions: null }) })

  it('takes patched assumptions as custom edits on the current scenario and undoes back', () => {
    st().init('AAPL', defs)
    st().applyScenario('bear')
    const patched = { ...defs.bear, ebit_margin_target: defs.bear.ebit_margin_target - 0.05 }
    st().applyPatch(patched)
    expect(st().assumptions).toEqual(patched)
    expect(st().scenario).toBe('custom')
    expect(st().origin).toBe('bear')
    st().undo()
    expect(st().assumptions).toEqual(defs.bear)
    expect(st().scenario).toBe('bear')
  })
})
