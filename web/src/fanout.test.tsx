import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import type { CompanyReady } from './api/types'
import fixture from './fixtures/company.json'
import { useAssumptions } from './store'

// count SliderField renders per field id: the measure of the slider fan-out (#77)
const renders = vi.hoisted(() => new Map<string, number>())
vi.mock('./components/SliderField', async (orig) => {
  const real = await orig<typeof import('./components/SliderField')>()
  return {
    ...real,
    SliderField: (p: Parameters<typeof real.SliderField>[0]) => { renders.set(p.id, (renders.get(p.id) ?? 0) + 1); return real.SliderField(p) },
  }
})

const co = fixture as unknown as CompanyReady
beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(cleanup)

describe('slider fan-out (#77)', () => {
  it('moving one slider re-renders that row only, not every assumption', async () => {
    localStorage.clear(); useAssumptions.setState({ ticker: null, defaults: null, assumptions: null }); useAssumptions.getState().init('AAPL', co.default_assumptions)
    const { AssumptionPanel } = await import('./components/AssumptionPanel')
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })}><AssumptionPanel company={co} errors={{}} /></QueryClientProvider>)
    const rows = renders.size
    expect(rows).toBeGreaterThan(15)
    renders.clear()
    act(() => { fireEvent.change(screen.getByLabelText('Tax rate slider'), { target: { value: '0.2' } }) })
    expect(renders.get('tax_rate')).toBe(1)
    // only rows whose bounds or values depend on the tax rate may follow it; nothing close to the whole panel
    expect(renders.size).toBeLessThanOrEqual(2)
  })
})
