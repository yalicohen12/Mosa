import { describe, expect, it } from 'vitest'
import baserates from '../fixtures/baserates.json'
import company from '../fixtures/company.json'
import companyRi from '../fixtures/company-ri.json'
import companyRiSofi from '../fixtures/company-ri-sofi.json'
import financials from '../fixtures/financials.json'
import mcConfig from '../fixtures/mc-config.json'
import mcConfigRi from '../fixtures/mc-config-ri.json'
import mcResult from '../fixtures/mc-result.json'
import mcResultRi from '../fixtures/mc-result-ri.json'
import relative from '../fixtures/relative.json'
import relativeRi from '../fixtures/relative-ri.json'
import sensitivity from '../fixtures/sensitivity.json'
import sensitivityRi from '../fixtures/sensitivity-ri.json'
import valuation from '../fixtures/valuation.json'
import valuationRi from '../fixtures/valuation-ri.json'
import { ApiError, check } from './client'
import * as S from './gen/schemas'

// Fixture mode (VITE_USE_FIXTURES=1) runs every fixture through the same validators as live responses, so a fixture that
// drifted from the server's models would break the app there. Catch it here instead (the server side checks the same
// fixtures against the pydantic models in tests/contract/).
const cases: [string, { safeParse(d: unknown): { success: boolean } }, unknown][] = [
  ['company.json', S.companyResponse, company], ['company-ri.json', S.companyResponse, companyRi],
  ['company-ri-sofi.json', S.companyResponse, companyRiSofi], ['relative.json', S.relativeViewResponse, relative],
  ['relative-ri.json', S.relativeViewResponse, relativeRi], ['valuation.json', S.ValuationResult, valuation],
  ['valuation-ri.json', S.RIResult, valuationRi], ['sensitivity.json', S.SensitivityGrid, sensitivity],
  ['sensitivity-ri.json', S.SensitivityGrid, sensitivityRi], ['mc-config.json', S.MCConfig, mcConfig],
  ['mc-config-ri.json', S.MCConfig, mcConfigRi], ['mc-result.json', S.MCResult, mcResult], ['mc-result-ri.json', S.MCResult, mcResultRi],
  ['baserates.json', S.CompanyBaseRatesOut, baserates], ['financials.json', S.FinancialsOut, financials],
]

describe('API contract', () => {
  it.each(cases)('fixture %s matches the generated schema', (_, schema, data) => {
    expect(schema.safeParse(data).success).toBe(true)
  })

  it('a body that does not match is a non-retryable invalid_response naming the field', () => {
    const bad = { ...valuation, value_per_share: 'n/a' }
    let err: unknown
    try { check(S.ValuationResult, bad, '/api/companies/AAPL/valuation') } catch (e) { err = e }
    expect(err).toBeInstanceOf(ApiError)
    const e = err as ApiError
    expect(e.code).toBe('invalid_response')
    expect(e.retryable).toBe(false)
    expect(e.message).toContain('value_per_share')
  })

  it('a valid body comes back typed and unchanged', () => {
    expect(check(S.ValuationResult, valuation, 'fixture').value_per_share).toBe(valuation.value_per_share)
  })
})
