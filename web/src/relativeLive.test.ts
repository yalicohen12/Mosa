import { afterEach, describe, expect, it, vi } from 'vitest'
import { getRelative } from './api/client'
import type { Assumptions } from './api/types'
import fixture from './fixtures/company.json'

afterEach(() => { vi.unstubAllGlobals() })
const a = (fixture as unknown as { default_assumptions: { base: Assumptions } }).default_assumptions.base

describe('relative blend source (#10)', () => {
  it('posts the live assumptions so the DCF side follows edits', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ status: 'unsupported', ticker: 'T', name: 'T', reason: 'x' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    await getRelative('T', 0.3, undefined, a)
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/companies/T/relative')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual({ assumptions: a, dcf_weight: 0.3 })
  })
  it('falls back to the defaults view (GET) without live assumptions', async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ status: 'unsupported', ticker: 'T', name: 'T', reason: 'x' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    await getRelative('T', 0.5, undefined, null)
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe('/api/companies/T/relative?dcf_weight=0.5')
  })
})
