import { beforeEach, describe, expect, it } from 'vitest'
import type { CompanyRI, RIValuation } from './api/types'
import { riBounds } from './bounds'
import company from './fixtures/company-ri.json'
import sofi from './fixtures/company-ri-sofi.json'
import valuation from './fixtures/valuation-ri.json'
import { fieldRows, multsFor } from './relative'
import { historySeries, roeGapPt, sumPv } from './ri'
import { loadRI, useRI } from './store'

const co = company as unknown as CompanyRI
const val = valuation as unknown as RIValuation

describe('ri helpers', () => {
  it('history series drops TTM and keeps nulls', () => {
    const s = historySeries([...co.history, { label: 'FY2026', book_value_ps: 1, tangible_bv_ps: 1, eps: 1, roe: null, rotce: null, payout: null }])
    expect(s.labels).not.toContain('TTM')
    expect(s.roe.at(-1)).toBeNull()
  })
  it('fixture value = BV0 + sum PV + PV TV', () => {
    expect(val.bv0 + sumPv(val.rows) + val.tv_pv).toBeCloseTo(val.value_per_share, 1)
  })
  it('roeGapPt', () => {
    expect(roeGapPt(0.2, 0.15)).toBeCloseTo(5)
    expect(roeGapPt(null, 0.15)).toBeNull()
  })
  it('terminal growth is capped by risk-free and Ke - 1pt; Ke floor follows g', () => {
    const a = { ...co.default_assumptions.base, risk_free: 0.04, cost_of_equity: 0.045 }
    expect(riBounds('terminal_growth', a)[1]).toBeCloseTo(0.035)
    expect(riBounds('cost_of_equity', { ...a, terminal_growth: 0.05 })[0]).toBeCloseTo(0.06)
  })
  it('financial multiples are P/E, P/B, P/TBV only; others keep P/TBV out', () => {
    expect(multsFor(true).map(([k]) => k)).toEqual(['pe', 'pb', 'ptbv'])
    expect(multsFor(false).map(([k]) => k)).not.toContain('ptbv')
    const rows = fieldRows([], multsFor(true))
    expect(rows.filter((r) => r.kind === 'peer').map((r) => r.label)).toEqual(['P/E (peers)', 'P/B (peers)', 'P/TBV (peers)'])
  })
})

describe('RI store', () => {
  beforeEach(() => { localStorage.clear(); useRI.setState({ ticker: null, defaults: null }) })
  it('keeps per-ticker edits across re-init and resets to scenario', () => {
    useRI.getState().init('JPM', co.default_assumptions)
    useRI.getState().set('roe_end', 0.14)
    expect(useRI.getState().scenario).toBe('custom')
    expect(loadRI('JPM')?.assumptions.roe_end).toBe(0.14)
    useRI.setState({ ticker: null, defaults: null }) // simulate reload
    useRI.getState().init('JPM', co.default_assumptions)
    expect(useRI.getState().assumptions?.roe_end).toBe(0.14)
    useRI.getState().applyScenario('bull')
    expect(useRI.getState().assumptions).toEqual(co.default_assumptions.bull)
    useRI.getState().init('SOFI', (sofi as unknown as CompanyRI).default_assumptions)
    expect(useRI.getState().assumptions?.cost_of_equity).toBe(0.115)
  })
})
