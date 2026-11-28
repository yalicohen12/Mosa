import { beforeEach, describe, expect, it, vi } from 'vitest'
import fixture from './fixtures/company.json'
import cfgFix from './fixtures/mc-config.json'
import resultFix from './fixtures/mc-result.json'
import type { CompanyReady, MCConfig } from './api/types'
import { addPair, isEdited, isStale, mcKey, mcReset, mcResetAction, mcRun, patchVar, removePair, setRho, switchDist } from './mc'
import { useAssumptions, useMC } from './store'

const co = fixture as unknown as CompanyReady
const cfg = cfgFix as unknown as MCConfig
const a = co.default_assumptions.base

describe('stale detection', () => {
  const k = mcKey(a, cfg, 10000, 42)
  it('fresh when nothing changed, stale on any input change', () => {
    expect(isStale(k, mcKey(a, cfg, 10000, 42))).toBe(false)
    expect(isStale(k, mcKey({ ...a, beta: 1.3 }, cfg, 10000, 42))).toBe(true)
    expect(isStale(k, mcKey(a, patchVar(cfg, 'wacc', { sd: 0.02 }), 10000, 42))).toBe(true)
    expect(isStale(k, mcKey(a, cfg, 5000, 42))).toBe(true)
    expect(isStale(k, mcKey(a, cfg, 10000, 7))).toBe(true)
    expect(isStale(null, k)).toBe(true)
  })
})

describe('config editing', () => {
  it('edits, pairs and dist switching', () => {
    expect(isEdited(patchVar(cfg, 'wacc', { sd: 0.02 }), cfg)).toBe(true)
    expect(isEdited(cfg, cfg)).toBe(false)
    expect(setRho(cfg, 0, 0.9).correlations[0].rho).toBe(0.9)
    expect(removePair(cfg, 0).correlations).toHaveLength(cfg.correlations.length - 1)
    expect(addPair(cfg, 'wacc', 'wacc')).toBe(cfg)
    const c2 = addPair(cfg, 'wacc', 'ebit_margin_target')
    expect(c2.correlations).toHaveLength(cfg.correlations.length + 1)
    expect(addPair(c2, 'ebit_margin_target', 'wacc')).toBe(c2) // no duplicate in either order
    const w = cfg.variables.find((v) => v.name === 'wacc')!
    const t = switchDist(w, 'triangular')
    expect(t.low).toBeCloseTo(w.center - 2 * w.sd!)
    expect(t.high).toBeCloseTo(w.center + 2 * w.sd!)
  })
})

describe('reset / run flow (fixture API)', () => {
  beforeEach(() => {
    const json = async (url: string) => (url.endsWith('/defaults') ? cfg : { ...resultFix, config: cfg }) // a full MC result: responses are validated
    vi.stubGlobal('fetch', vi.fn(async (url: string) => ({ ok: true, json: () => json(String(url)) })))
    useAssumptions.getState().init('AAPL', co.default_assumptions)
    useMC.getState().start('AAPL')
  })
  it('reset restores server defaults after an edit', async () => {
    await mcReset('AAPL', a)
    useMC.getState().patch({ config: patchVar(cfg, 'wacc', { sd: 0.05 }) })
    expect(isEdited(useMC.getState().config, useMC.getState().defaults)).toBe(true)
    await mcReset('AAPL', a)
    expect(useMC.getState().config).toEqual(cfg)
    expect(isEdited(useMC.getState().config, useMC.getState().defaults)).toBe(false)
  })
  it('run stores the result keyed to its inputs', async () => {
    await mcRun('AAPL')
    const s = useMC.getState()
    expect(s.result).not.toBeNull()
    expect(isStale(s.ranKey, mcKey(useAssumptions.getState().assumptions, s.config, s.n, s.seed))).toBe(false)
    useAssumptions.getState().set('beta', 1.5)
    expect(isStale(s.ranKey, mcKey(useAssumptions.getState().assumptions, s.config, s.n, s.seed))).toBe(true)
  })
  it('a run that completes after a ticker switch leaves the new ticker alone', async () => {
    let fail: (e: Error) => void = () => {}
    vi.stubGlobal('fetch', vi.fn((url: string) => (String(url).endsWith('/defaults')
      ? Promise.resolve({ ok: true, json: async () => cfg })
      : new Promise((_, rej) => { fail = rej }))))
    const p = mcRun('AAPL')
    await vi.waitFor(() => expect(useMC.getState().config).not.toBeNull()) // waiting on the run request
    useMC.getState().start('MSFT')
    useMC.getState().patch({ busy: true }) // MSFT's own run in flight
    fail(new Error('AAPL failed'))
    await p
    expect(useMC.getState()).toMatchObject({ ticker: 'MSFT', busy: true, error: null, result: null })
  })
  it('reset errors reach the banner and reset holds busy', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status: 422, json: async () => ({ detail: 'bad assumptions' }) })))
    const p = mcResetAction('AAPL', a)
    expect(useMC.getState().busy).toBe(true)
    await p
    expect(useMC.getState()).toMatchObject({ busy: false, error: 'bad assumptions' })
  })
})
