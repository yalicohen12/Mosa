import { create } from 'zustand'
import type { Assumptions, MCConfig, MCResult, RIAssumptions, RIScenarioSet, ScenarioSet } from './api/types'
import { decodeAssumptions, type Origin, type Rec, type UrlInit } from './urlstate'

export type ScenarioName = Origin | 'custom'

// ---- Per-ticker persistence, shared by both models (a revisit or refetch keeps the user's edits) ----
interface Saved<A> { scenario: ScenarioName; origin: Origin; assumptions: A }
const keyOf = (model: string, t: string) => `mosa:assumptions:${model}:${t}`
export const loadSaved = <A,>(model: string, t: string, legacyKey?: string): Saved<A> | null => {
  try { return JSON.parse(localStorage.getItem(keyOf(model, t)) ?? (legacyKey ? localStorage.getItem(legacyKey) : null) ?? 'null') } catch { return null }
}
const save = (model: string, t: string, v: Saved<unknown>) => {
  try { localStorage.setItem(keyOf(model, t), JSON.stringify(v)) } catch { /* storage unavailable */ }
}

interface Snapshot<A> { scenario: ScenarioName; origin: Origin; assumptions: A }
interface AState<A, D extends Record<Origin, A>> {
  ticker: string | null
  defaults: D | null
  scenario: ScenarioName
  origin: Origin // scenario whose values are the per-field "default"
  assumptions: A | null
  prev: Snapshot<A> | null // what a scenario click replaced, so it can be undone
  /** Precedence: URL (shared link) > localStorage > server defaults. */
  init: (ticker: string, defaults: D, url?: UrlInit | null) => void
  set: <K extends keyof A>(field: K, value: A[K]) => void
  applyScenario: (s: Origin) => void
  undo: () => void
  resetField: (field: keyof A) => void
  reset: () => void
}

const modified = (a: unknown, d: unknown) => JSON.stringify(a) !== JSON.stringify(d)

function makeStore<A extends object, D extends Record<Origin, A>>(model: string, legacyKey?: (t: string) => string, norm?: (a: A, field: keyof A, value: unknown) => A) {
  return create<AState<A, D>>((set, get) => {
    const put = (p: Partial<AState<A, D>>) => {
      set(p)
      const s = get()
      if (s.ticker && s.assumptions) save(model, s.ticker, { scenario: s.scenario, origin: s.origin, assumptions: s.assumptions })
    }
    return {
      ticker: null, defaults: null, scenario: 'base', origin: 'base', assumptions: null, prev: null,
      init: (ticker, defaults, url) => {
        if (get().ticker === ticker && get().defaults === defaults) return
        const fresh = { ticker, defaults, prev: null }
        if (url) {
          const a = decodeAssumptions(defaults[url.origin] as unknown as Rec, url.diff) as unknown as A
          set({ ...fresh, origin: url.origin, scenario: modified(a, defaults[url.origin]) ? 'custom' : url.origin, assumptions: a })
          return
        }
        const saved = loadSaved<A>(model, ticker, legacyKey?.(ticker))
        // saved values only apply when they carry every current field (the schema may have grown)
        const ok = saved && Object.keys(defaults.base).every((k) => k in saved.assumptions)
        set(ok ? { ...fresh, scenario: saved.scenario, origin: saved.origin, assumptions: saved.assumptions } : { ...fresh, scenario: 'base', origin: 'base', assumptions: { ...defaults.base } })
      },
      set: (field, value) => {
        const s = get()
        if (!s.assumptions) return
        const a = norm ? norm(s.assumptions, field, value) : { ...s.assumptions, [field]: value }
        put({ assumptions: a, scenario: 'custom', prev: null })
      },
      applyScenario: (name) => {
        const s = get()
        if (!s.defaults) return
        // keep what the click discards when the user had edits, so "Undo" can bring it back
        const lost = s.assumptions && modified(s.assumptions, s.defaults[s.origin]) ? { scenario: s.scenario, origin: s.origin, assumptions: s.assumptions } : null
        put({ scenario: name, origin: name, assumptions: { ...s.defaults[name] }, prev: lost })
      },
      undo: () => { const p = get().prev; if (p) put({ ...p, prev: null }) },
      resetField: (field) => {
        const s = get()
        if (s.defaults && s.assumptions) put({ assumptions: { ...s.assumptions, [field]: s.defaults[s.origin][field] }, scenario: 'custom', prev: null })
      },
      reset: () => get().applyScenario('base'),
    }
  })
}

export const useAssumptions = makeStore<Assumptions, ScenarioSet>('fcff', undefined, (a, field, value) => {
  const n = { ...a, [field]: value } as Assumptions
  if (field === 'horizon_years' && n.margin_converge_years > (value as number)) n.margin_converge_years = value as number
  if (field === 'horizon_years' && n.growth_path) { // keep the custom path the same length as the horizon
    const len = value as number, gp = n.growth_path.slice(0, len)
    while (gp.length < len) gp.push(gp[gp.length - 1])
    n.growth_path = gp
  }
  return n
})
export const useRI = makeStore<RIAssumptions, RIScenarioSet>('ri', (t) => `ri-assumptions:${t}`)
export const loadRI = (t: string) => loadSaved<RIAssumptions>('ri', t, `ri-assumptions:${t}`)

// ---- Monte Carlo tab state (survives tab switches; reset when the ticker changes) ----
interface MCState {
  ticker: string | null
  config: MCConfig | null
  defaults: MCConfig | null // last server defaults, to detect edits / reset
  defaultsKey: string | null // assumptions the defaults were centred on
  n: number
  seed: number
  result: MCResult | null
  ranKey: string | null
  busy: boolean
  error: string | null
  start: (ticker: string) => void
  patch: (p: Partial<Omit<MCState, 'start' | 'patch'>>) => void
}
const MC_EMPTY = { config: null, defaults: null, defaultsKey: null, n: 10000, seed: 42, result: null, ranKey: null, busy: false, error: null }
export const useMC = create<MCState>((set) => ({
  ticker: null, ...MC_EMPTY,
  start: (ticker) => set({ ticker, ...MC_EMPTY }),
  patch: (p) => set(p),
}))
