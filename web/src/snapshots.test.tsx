import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Assumptions, RIAssumptions, Snapshot } from './api/types'

const store: Snapshot[] = []
const created: { a: Assumptions | RIAssumptions; label?: string }[] = []
vi.mock('./api/client', async (orig) => ({
  ...(await orig<typeof import('./api/client')>()),
  listSnapshots: async () => [...store],
  createSnapshot: async (ticker: string, a: Assumptions | RIAssumptions, label?: string) => {
    created.push({ a, label })
    const s: Snapshot = { id: String(store.length + 1), ticker, kind: 'manual', label: label ?? null, note: null, assumptions: a,
      data_version: 'n14', engine_version: 'dev', price: 50, price_as_of: '2026-11-20', value_per_share: 123.45, created_at: '2026-11-21T10:00:00Z' }
    store.unshift(s)
    return s
  },
}))
vi.mock('./lib/notify', () => ({ notify: async () => undefined }))
const { SnapshotsCard } = await import('./components/Snapshots')

afterEach(() => { cleanup(); store.length = 0; created.length = 0 })

const renderCard = (a: Assumptions | null) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <SnapshotsCard ticker="AAPL" assumptions={a} />
  </QueryClientProvider>,
)

describe('snapshots card', () => {
  it('saves the current assumptions with a label and lists the server value', async () => {
    const a = { revenue_growth_y1: 0.1 } as Assumptions
    renderCard(a)
    expect(await screen.findByText(/No snapshots yet/)).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Snapshot label (optional)'), { target: { value: '  first look ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
    expect(await screen.findByText('$123.45')).toBeTruthy()
    expect(screen.getByText('first look')).toBeTruthy()
    expect(created).toEqual([{ a, label: 'first look' }])
  })

  it('cannot save before assumptions are loaded', async () => {
    renderCard(null)
    expect((screen.getByRole('button', { name: 'Save snapshot' }) as HTMLButtonElement).disabled).toBe(true)
  })
})
