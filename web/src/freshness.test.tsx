import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { CompanyReady, DataVersion } from './api/types'
import { ago, filingText } from './freshness'

const dv: DataVersion = {
  normalizer: 15,
  latest_filing: { form: '10-Q', filed: '2026-10-31', period_end: '2026-09-27', fiscal_year: 2026, fiscal_quarter: 3 },
  fundamentals_as_of: '2026-11-20T09:00:00Z',
  prices_as_of: '2026-11-19',
  key: 'n15:2026-10-31:2026-11-19:-',
}

vi.mock('./api/client', () => ({ refreshCompany: vi.fn(async () => ({ status: 'ready', ticker: 'AAPL', data_version: dv })) }))
vi.mock('./lib/notify', () => ({ notify: vi.fn(async () => undefined) }))
afterEach(cleanup)

describe('freshness text', () => {
  it('names the form, fiscal period and dates', () => {
    expect(filingText(dv)).toBe('10-Q · Q3 FY2026, period ended Sep 27, 2026, filed Oct 31, 2026')
    expect(filingText({ ...dv, latest_filing: { ...dv.latest_filing!, form: '10-K', fiscal_quarter: null } })).toMatch(/^10-K · FY2026/)
    expect(filingText({ ...dv, latest_filing: null })).toBe('no 10-K or 10-Q found')
  })
  it('relative time', () => {
    const now = Date.parse('2026-11-20T12:00:00Z')
    expect(ago('2026-11-20T11:59:30Z', now)).toBe('just now')
    expect(ago('2026-11-20T11:30:00Z', now)).toBe('30 min ago')
    expect(ago('2026-11-20T09:00:00Z', now)).toBe('3 h ago')
    expect(ago('2026-11-17T12:00:00Z', now)).toBe('3 days ago')
  })
})

describe('FreshnessStrip', () => {
  it('shows filing and price date and refreshes the company query', async () => {
    const { FreshnessStrip } = await import('./components/Freshness')
    const { refreshCompany } = await import('./api/client')
    const qc = new QueryClient()
    const company = { status: 'ready', ticker: 'AAPL', data_version: dv } as unknown as CompanyReady
    render(<QueryClientProvider client={qc}><FreshnessStrip company={company} /></QueryClientProvider>)
    expect(screen.getByLabelText('Data freshness').textContent).toContain('10-Q · Q3 FY2026')
    expect(screen.getByLabelText('Data freshness').textContent).toContain('Nov 19, 2026')
    fireEvent.click(screen.getByRole('button', { name: /Refresh/ }))
    await waitFor(() => expect(qc.getQueryData(['company', 'AAPL'])).toBeTruthy())
    expect(refreshCompany).toHaveBeenCalledWith('AAPL')
  })
  it('renders nothing without a data_version', async () => {
    const { FreshnessStrip } = await import('./components/Freshness')
    const { container } = render(<QueryClientProvider client={new QueryClient()}><FreshnessStrip company={{ status: 'ready', ticker: 'X' } as unknown as CompanyReady} /></QueryClientProvider>)
    expect(container.textContent).toBe('')
  })
})
