import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Assumptions, Rerun, Snapshot } from './api/types'

const snap: Snapshot = { id: 's1', ticker: 'AAPL', kind: 'manual', label: 'Q3 look', note: null, assumptions: {} as Assumptions,
  data_version: 'n14', engine_version: 'dev', price: 80, price_as_of: '2026-01-02', value_per_share: 100, created_at: '2026-01-02T10:00:00Z' }
const result: Rerun = {
  snapshot_id: 's1', ticker: 'AAPL', created_at: snap.created_at,
  then: { value_per_share: 100, price: 80, price_as_of: '2026-01-02', data_version: 'n14', margin_of_safety: 0.2 },
  now: { value_per_share: 110, price: 99, price_as_of: '2026-11-21', data_version: 'n15', margin_of_safety: 0.1 },
  steps: [
    { group: 'fundamentals', label: 'Revenue base (new filings)', value_before: 100, value_after: 115, delta: 15 },
    { group: 'macro', label: 'Risk-free rate and equity risk premium', value_before: 115, value_after: 110, delta: -5 },
  ],
  mos_value_effect: 0.0727, mos_price_effect: -0.1727, defaults_value_now: 105, notes: ['pipeline changed (n14 -> n15)'],
}
const calls: string[] = []
vi.mock('./api/client', async (orig) => ({
  ...(await orig<typeof import('./api/client')>()),
  listSnapshots: async () => [snap],
  rerunSnapshot: async (id: string) => { calls.push(id); return result },
}))
vi.mock('./lib/notify', () => ({ notify: async () => undefined }))
const { SnapshotsCard } = await import('./components/Snapshots')

afterEach(() => { cleanup(); calls.length = 0 })

describe('snapshot re-run', () => {
  it('shows the waterfall, MoS split, defaults comparison and notes, and hides again', async () => {
    render(<QueryClientProvider client={new QueryClient()}><SnapshotsCard ticker="AAPL" assumptions={null} /></QueryClientProvider>)
    fireEvent.click(await screen.findByRole('button', { name: 'What changed?' }))
    expect(await screen.findByText('Revenue base (new filings)')).toBeTruthy()
    expect(calls).toEqual(['s1'])
    expect(screen.getByText('+$15.00')).toBeTruthy()
    expect(screen.getByText('−$5.00')).toBeTruthy()
    expect(screen.getByText(/from the value/).textContent).toMatch(/\+7\.3% from the value, −17\.3% from the price/)
    expect(screen.getByText(/Today's default assumptions would give \$105\.00/)).toBeTruthy()
    expect(screen.getByText(/pipeline changed/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Hide' }))
    expect(screen.queryByText('Revenue base (new filings)')).toBeNull()
  })
})
