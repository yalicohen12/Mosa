import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Assumptions } from './api/types'
import { beginPointerDrag, KEY_IDLE_MS, keyStep, resetDrag } from './drag'

type Call = { g: number; reverse: boolean }
const valuations: Call[] = []
const grids: number[] = []
vi.mock('./api/client', async (orig) => ({
  ...(await orig<typeof import('./api/client')>()),
  getValuation: (_t: string, a: Assumptions, _s?: AbortSignal, opts?: { reverse?: boolean }) => {
    const reverse = opts?.reverse ?? true
    valuations.push({ g: a.revenue_growth_y1, reverse })
    return new Promise((res) => setTimeout(() => res({ value: a.revenue_growth_y1, reverse: reverse ? { wacc: { implied: a.revenue_growth_y1 } } : null }), 20))
  },
  getSensitivity: (_t: string, body: { assumptions: Assumptions }) => {
    grids.push(body.assumptions.revenue_growth_y1)
    return new Promise((res) => setTimeout(() => res({ grid: body.assumptions.revenue_growth_y1 }), 20))
  },
}))
const { useSensitivity, useValuation } = await import('./hooks')

function Probe({ g }: { g: number }) {
  const a = { revenue_growth_y1: g } as Assumptions
  const v = useValuation('AAPL', a)
  useSensitivity('AAPL', a)
  const rev = (v.data as { reverse?: { wacc: { implied: number } } | null } | undefined)?.reverse
  return <span>{String(rev?.wacc.implied)}</span>
}

function setup() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const wrap = (n: ReactNode) => <QueryClientProvider client={qc}>{n}</QueryClientProvider>
  return wrap
}

beforeEach(() => { vi.useFakeTimers(); valuations.length = 0; grids.length = 0; resetDrag() })
afterEach(() => { vi.useRealTimers(); resetDrag() })

describe('drag phase (#62)', () => {
  it('skips reverse DCF and the grid while dragging, then sends one full request on release', async () => {
    const wrap = setup()
    const view = render(wrap(<Probe g={0} />))
    await act(() => vi.advanceTimersByTimeAsync(100))
    expect(valuations).toEqual([{ g: 0, reverse: true }])
    expect(grids).toEqual([0])

    act(() => beginPointerDrag())
    for (let i = 1; i <= 10; i++) {
      view.rerender(wrap(<Probe g={i} />))
      await act(() => vi.advanceTimersByTimeAsync(30))
    }
    const during = valuations.slice(1)
    expect(during.length).toBeGreaterThan(2)
    expect(during.every((c) => !c.reverse)).toBe(true)
    expect(grids).toEqual([0]) // the heatmap holds its settled inputs
    expect(view.container.textContent).toBe('0') // the reverse table keeps its last values, no blanking

    act(() => { window.dispatchEvent(new Event('pointerup')) })
    await act(() => vi.advanceTimersByTimeAsync(200))
    const after = valuations.slice(1 + during.length)
    expect(after).toEqual([{ g: 10, reverse: true }])
    expect(grids).toEqual([0, 10])
    expect(view.container.textContent).toBe('10')
  })

  it('keyboard steps count as one drag until the keys go idle', async () => {
    const wrap = setup()
    const view = render(wrap(<Probe g={0} />))
    await act(() => vi.advanceTimersByTimeAsync(100))
    for (let i = 1; i <= 3; i++) {
      act(() => keyStep())
      view.rerender(wrap(<Probe g={i} />))
      await act(() => vi.advanceTimersByTimeAsync(100))
    }
    expect(grids).toEqual([0])
    await act(() => vi.advanceTimersByTimeAsync(KEY_IDLE_MS + 100))
    expect(grids).toEqual([0, 3])
    expect(valuations.at(-1)).toEqual({ g: 3, reverse: true })
  })
})
