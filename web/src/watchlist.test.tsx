import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { WatchRow } from './api/types'

const rows: WatchRow[] = []
const row = (ticker: string, extra: Partial<WatchRow> = {}): WatchRow => ({
  ticker, name: `${ticker} Inc`, price: 80, value: 100, margin_of_safety: 0.2, latest_filing: '2026-11-01', seen_filing: '2026-08-01',
  new_filing: false, added_at: '2026-11-21T00:00:00Z', last_snapshot_at: null, last_snapshot_value: null, error: null, red_flags: [], ...extra,
})
const seenCalls: string[] = []
vi.mock('./api/client', async (orig) => ({
  ...(await orig<typeof import('./api/client')>()),
  getWatchlist: async () => ({ rows: rows.map((r) => ({ ...r })), theses: 2, kept_current: 1 }),
  watch: async (t: string) => { const r = row(t); rows.push(r); return r },
  unwatch: async (t: string) => { rows.splice(rows.findIndex((r) => r.ticker === t), 1) },
  markSeen: async (t: string) => { seenCalls.push(t); const r = rows.find((x) => x.ticker === t)!; Object.assign(r, { new_filing: false }); return { ...r } },
}))
vi.mock('./lib/notify', () => ({ notify: async () => undefined }))
const { WatchButton, WatchlistPanel } = await import('./components/Watchlist')

afterEach(() => { cleanup(); rows.length = 0; seenCalls.length = 0 })

const wrap = (ui: ReactNode) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>,
)

describe('watchlist', () => {
  it('the company button toggles membership', async () => {
    wrap(<WatchButton ticker="AAPL" />)
    const b = await screen.findByRole('button', { name: 'Watch' })
    await waitFor(() => expect((b as HTMLButtonElement).disabled).toBe(false))
    fireEvent.click(b)
    expect(await screen.findByRole('button', { name: 'Watching' })).toBeTruthy()
    expect(rows.map((r) => r.ticker)).toEqual(['AAPL'])
    fireEvent.click(screen.getByRole('button', { name: 'Watching' }))
    expect(await screen.findByRole('button', { name: 'Watch' })).toBeTruthy()
    expect(rows).toEqual([])
  })

  it('lists rows with the new-filing badge, TKC count, mark seen and sort by MoS', async () => {
    rows.push(row('AAPL', { margin_of_safety: 0.05 }), row('MSFT', { new_filing: true, margin_of_safety: 0.3 }))
    wrap(<WatchlistPanel />)
    expect(await screen.findByText('1 of 2 theses current')).toBeTruthy()
    expect(screen.getAllByText('New filing')).toHaveLength(1)
    const tickers = () => screen.getAllByRole('link').map((a) => a.textContent)
    expect(tickers()).toEqual(['AAPL', 'MSFT'])
    fireEvent.change(screen.getByLabelText('Sort'), { target: { value: 'mos' } })
    expect(tickers()).toEqual(['MSFT', 'AAPL'])
    fireEvent.click(screen.getByRole('button', { name: 'Mark MSFT filing as seen' }))
    await waitFor(() => expect(screen.queryByText('New filing')).toBeNull())
    expect(seenCalls).toEqual(['MSFT'])
  })

  it('shows a red-flag badge linking to the 8-K, named for screen readers', async () => {
    rows.length = 0
    rows.push(row('ORCL', { red_flags: [{ filed: '2026-10-01', title: '8-K item 4.02: Non-reliance on previously issued financial statements', url: 'https://www.sec.gov/x' }] }))
    wrap(<WatchlistPanel />)
    const flag = await screen.findByRole('link', { name: /1 red-flag 8-K filing in the last year: 8-K item 4\.02/ })
    expect(flag.getAttribute('href')).toBe('https://www.sec.gov/x')
    expect(flag.textContent).toContain('Red flag')
    rows.length = 0
  })

  it('renders nothing for an empty list', async () => {
    const { container } = wrap(<WatchlistPanel />)
    await new Promise((r) => setTimeout(r, 20))
    expect(container.textContent).toBe('')
  })
})
