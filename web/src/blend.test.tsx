import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import type { CompanyReady, RelativeReady } from './api/types'
import company from './fixtures/company.json'
import fixture from './fixtures/relative.json'
import { blendOf, withBlend } from './relative'

const R = fixture as unknown as RelativeReady
// the API's blend (app/engine/relative.py) for the same legs: w*dcf + (1-w)*relative, one missing side -> weight 0/1
const server = (dcf: number, rel: number, w: number) => dcf * w + rel * (1 - w)

describe('local blend matches the API (#72)', () => {
  it.each([0, 0.25, 0.5, 1])('w = %s matches to the cent', (w) => {
    const b = blendOf(R, w)!
    for (const n of ['low', 'mid', 'high'] as const) expect(b[n]).toBeCloseTo(server(R.dcf![n], R.relative_value![n], w), 2)
    expect(b.dcf_weight).toBe(w)
  })
  it('the fixture blend, made by the API at w = 0.5, is reproduced exactly', () => {
    const b = blendOf(R, 0.5)!
    for (const n of ['low', 'mid', 'high'] as const) expect(b[n]).toBeCloseTo(R.blended![n], 8)
  })
  it('a missing side gets weight 0 and the other 1, whatever the slider says; both missing = no blend', () => {
    expect(blendOf({ dcf: R.dcf, relative_value: null }, 0.3)).toMatchObject({ dcf_weight: 1, mid: R.dcf!.mid })
    expect(blendOf({ dcf: null, relative_value: R.relative_value }, 0.3)).toMatchObject({ dcf_weight: 0, mid: R.relative_value!.mid })
    expect(blendOf({ dcf: null, relative_value: null }, 0.3)).toBeNull()
  })
  it('the football field blend bar follows the weight', () => {
    const bar = withBlend(R, 1).football_field.bars.filter((b) => b.kind === 'blend')
    expect(bar).toHaveLength(1)
    expect(bar[0].mid).toBeCloseTo(R.dcf!.mid, 8)
  })
})

const calls = vi.hoisted(() => ({ n: 0 }))
vi.mock('./api/client', async (orig) => ({
  ...(await orig<typeof import('./api/client')>()),
  getRelative: async () => { calls.n++; return fixture },
}))

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(cleanup)

describe('weight slider', () => {
  it('re-blends without a request', async () => {
    const { RelativeTab } = await import('./components/Relative')
    const c = { ...(company as unknown as CompanyReady), ticker: (fixture as unknown as RelativeReady).ticker }
    render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><RelativeTab company={c} /></QueryClientProvider></MemoryRouter>)
    const slider = await screen.findByLabelText(/weight/)
    const before = calls.n
    await act(async () => { fireEvent.change(slider, { target: { value: '1' } }); await new Promise((r) => setTimeout(r, 400)) })
    expect(calls.n).toBe(before)
    expect(slider.closest('label')?.textContent).toMatch(/weight 100% · relative 0%/)
  })
})
