import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import type { CompanyRI, RIValuation } from './api/types'
import { RIForecastTable, RIPanel, RIReverseCard, RISummary } from './components/RI'
import company from './fixtures/company-ri.json'
import valuation from './fixtures/valuation-ri.json'
import { useRI } from './store'

const co = company as unknown as CompanyRI
const val = valuation as unknown as RIValuation

describe('RI components render against the fixtures', () => {
  beforeEach(() => { localStorage.clear(); useRI.setState({ ticker: null, defaults: null }); useRI.getState().init('JPM', co.default_assumptions) })
  it('panel edits flow into the store and scenario presets apply', () => {
    render(<RIPanel company={co} errors={{}} />)
    fireEvent.change(screen.getByLabelText('Cost of equity (Ke)'), { target: { value: '10' } })
    expect(useRI.getState().assumptions?.cost_of_equity).toBeCloseTo(0.1)
    fireEvent.click(screen.getByLabelText(/Tangible book/))
    expect(useRI.getState().assumptions?.use_tangible).toBe(false)
    fireEvent.click(screen.getByRole('radio', { name: 'Bear' }))
    expect(useRI.getState().assumptions).toEqual(co.default_assumptions.bear)
  })
  it('summary, forecast and reverse tables show the response', () => {
    const a = co.default_assumptions.base
    render(<><RISummary r={val} price={co.price} /><RIForecastTable r={val} /><RIReverseCard r={val} a={a} price={co.price} /></>)
    expect(screen.getByRole('table', { name: 'Residual income forecast' }).querySelectorAll('tbody tr')).toHaveLength(val.rows.length + 1)
    expect(screen.getByText(/Terminal value is/)).toBeTruthy()
    expect(screen.getByText(/pt$/)).toBeTruthy()
  })
})
