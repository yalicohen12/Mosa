import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from './api/client'
import { CompanyLoadError, ComputeErrorAlert } from './components/ErrorAlert'
import { companyError, computeError, isInputError } from './errors'

afterEach(cleanup)
const validation = () => new ApiError(422, [{ loc: ['body', 'assumptions', 'wacc'], msg: 'too low' }], { code: 'validation_error', message: 'wacc: too low', retryable: false })
const upstream = () => new ApiError(503, 'edgar_unavailable: timeout', { code: 'edgar_unavailable', message: 'edgar_unavailable: timeout', retryable: true })

describe('ApiError', () => {
  it('reads code, message and retryable from the body', () => {
    const e = upstream()
    expect([e.code, e.retryable, e.isInput, e.message]).toEqual(['edgar_unavailable', true, false, 'edgar_unavailable: timeout'])
  })
  it('falls back on the status when the body has no code (old server, proxy page)', () => {
    expect(new ApiError(502, 'Bad Gateway').code).toBe('upstream_unavailable')
    expect(new ApiError(502, 'Bad Gateway').retryable).toBe(true)
    expect(new ApiError(422, [{ loc: ['x'], msg: 'bad' }]).isInput).toBe(true)
    expect(new ApiError(404, 'x').retryable).toBe(false)
  })
})

describe('error copy', () => {
  it('says Input rejected only for validation errors', () => {
    expect(computeError(validation(), true)).toMatchObject({ kind: 'input', retryable: false })
    expect(computeError(validation(), true).text).toMatch(/^Input rejected\. Showing the last valid result\. wacc: too low/)
    const s = computeError(upstream(), true)
    expect(s.kind).toBe('server')
    expect(s.text).not.toMatch(/Input rejected/)
    expect(s.retryable).toBe(true)
    expect(isInputError(upstream())).toBe(false)
  })
  it('does not claim a last result when there is none', () => {
    expect(computeError(validation(), false).text).not.toMatch(/last/)
    expect(computeError(upstream(), false).text).not.toMatch(/last/)
  })
  it('separates unknown tickers from companies without financials', () => {
    expect(companyError(new ApiError(404, 'x', { code: 'ticker_not_found' }), 'ZZZZ').text).toBe('Unknown ticker ZZZZ.')
    const nf = companyError(new ApiError(404, 'x', { code: 'no_financials' }), 'SPY')
    expect(nf.text).toMatch(/No financial statements found for SPY/)
    expect(nf.retryable).toBe(false)
  })
})

describe('error alerts', () => {
  it('server error offers Retry and calls it', () => {
    const retry = vi.fn()
    render(<ComputeErrorAlert error={upstream()} hasLast onRetry={retry} />)
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(retry).toHaveBeenCalledOnce()
  })
  it('input error has no Retry', () => {
    render(<ComputeErrorAlert error={validation()} hasLast onRetry={() => {}} />)
    expect(screen.queryByRole('button', { name: 'Retry' })).toBeNull()
  })
  it('a missing company links back to search instead of offering a useless Retry', () => {
    render(<MemoryRouter><CompanyLoadError error={new ApiError(404, 'x', { code: 'no_financials' })} ticker="SPY" onRetry={() => {}} /></MemoryRouter>)
    expect(screen.queryByRole('button', { name: 'Retry' })).toBeNull()
    expect(screen.getByRole('link', { name: 'Search for another company' })).toBeTruthy()
  })
})
