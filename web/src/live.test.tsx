import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Assumptions } from './api/types'

const calls: number[] = []
let inFlight = 0, maxInFlight = 0
vi.mock('./api/client', async (orig) => ({
  ...(await orig<typeof import('./api/client')>()),
  getValuation: (_t: string, a: Assumptions) => {
    calls.push(a.revenue_growth_y1)
    inFlight++; maxInFlight = Math.max(maxInFlight, inFlight)
    return new Promise((res) => setTimeout(() => { inFlight--; res({ value: a.revenue_growth_y1 }) }, 40))
  },
}))
const { useValuation } = await import('./hooks')

function Probe({ g }: { g: number }) {
  const r = useValuation('AAPL', { revenue_growth_y1: g } as Assumptions)
  return <span>{String((r.data as { value?: number } | undefined)?.value)}</span>
}

beforeEach(() => { vi.useFakeTimers(); calls.length = 0; inFlight = 0; maxInFlight = 0 })
afterEach(() => vi.useRealTimers())

describe('live slider coalescing (#5)', () => {
  it('sends requests during a continuous drag, one at a time, and ends on the last value', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const wrap = (n: ReactNode) => <QueryClientProvider client={qc}>{n}</QueryClientProvider>
    const view = render(wrap(<Probe g={0} />))
    for (let i = 1; i <= 60; i++) {
      view.rerender(wrap(<Probe g={i} />))
      await act(() => vi.advanceTimersByTimeAsync(16))
    }
    await act(() => vi.advanceTimersByTimeAsync(500))
    expect(calls.length).toBeGreaterThanOrEqual(20)
    expect(maxInFlight).toBe(1)
    expect(calls.at(-1)).toBe(60)
    expect(view.container.textContent).toBe('60')
  })
})
