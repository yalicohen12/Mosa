import { ApiError } from './api/client'

export interface ErrorView {
  /** input: the server rejected these inputs; missing: the company or its data does not exist; server: anything else */
  kind: 'input' | 'missing' | 'server'
  text: string
  retryable: boolean
}

const fieldSummary = (e: ApiError) => {
  const errs = e.fieldErrors()
  return errs._ ?? Object.entries(errs).map(([k, m]) => `${k}: ${m}`).join('; ')
}

/** Copy for a failed company load. Switches on the API's `code`, so "Unknown ticker" is only said when the ticker is unknown. */
export function companyError(e: Error, ticker: string): ErrorView {
  if (e instanceof ApiError) {
    if (e.code === 'ticker_not_found' || (e.code === 'not_found' && e.status === 404)) return { kind: 'missing', text: `Unknown ticker ${ticker}.`, retryable: false }
    if (e.code === 'no_financials') return { kind: 'missing', text: `No financial statements found for ${ticker} on SEC EDGAR. Funds and ETFs do not file them.`, retryable: false }
    if (e.retryable) return { kind: 'server', text: `Could not load ${ticker}: ${e.message}. This is usually temporary.`, retryable: true }
    return { kind: 'server', text: `Could not load ${ticker}: ${e.message}`, retryable: false }
  }
  return { kind: 'server', text: `Could not load ${ticker}: ${e.message}`, retryable: true }
}

/** Copy for a failed valuation, sensitivity or simulation request. Only a validation error says "Input rejected". */
export function computeError(e: Error, hasLast: boolean): ErrorView {
  const last = hasLast ? ' Showing the last valid result.' : ''
  if (e instanceof ApiError && e.isInput) return { kind: 'input', text: `Input rejected.${last} ${fieldSummary(e)}`, retryable: false }
  const retryable = e instanceof ApiError ? e.retryable : true
  const lastServer = hasLast ? ' Showing the last result.' : ''
  return { kind: 'server', text: `Server problem: ${e.message}.${lastServer}${retryable ? ' You can retry.' : ''}`, retryable }
}

export const isInputError = (e: Error | null | undefined): boolean => e instanceof ApiError && e.isInput
