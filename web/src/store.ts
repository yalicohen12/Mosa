import { create } from 'zustand'
import type { Assumptions, MCConfig, MCResult, RIAssumptions, RIScenarioSet, ScenarioSet } from './api/types'
import { decodeAssumptions, type Origin, type Rec, type UrlInit } from './urlstate'

export type ScenarioName = Origin | 'custom'

// ---- Per-ticker persistence, shared by both models (a revisit or refetch keeps the user's edits) ----
// A draft stores only the fields that differ from its origin scenario, so improved server defaults still reach
// every field the user did not touch (#92). Drafts are capped at MAX_DRAFTS, least recently saved dropped first.
interface Saved<A> { scenario: ScenarioName; origin: Origin; diff?: Partial<A>; assumptions?: A /* legacy: full copy */ }
const keyOf = (model: string, t: string) => `mosa:assumptions:${model}:${t}`
const INDEX = 'mosa:drafts'
export const MAX_DRAFTS = 20
export const loadSaved = <A,>(model: string, t: string, legacyKey?: string): Saved<A> | null => {
  try { return JSON.parse(localStorage.getItem(keyOf(model, t)) ?? (legacyKey ? localStorage.getItem(legacyKey) : null) ?? 'null') } catch { return null }
}
const touchIndex = (key: string, keep: boolean) => {
  let idx: string[] = []
  try { idx = JSON.parse(localStorage.getItem(INDEX) ?? '[]') } catch { /* corrupt index: start over */ }
  idx = idx.filter((k) => k !== key)
  if (keep) idx.push(key)
  while (idx.length > MAX_DRAFTS) localStorage.removeItem(idx.shift()!)
  localStorage.setItem(INDEX, JSON.stringify(idx))
}
const save = (model: string, t: string, v: Saved<unknown> | null, legacyKey?: string) => {
  try {
    const key = keyOf(model, t)
    if (legacyKey) localStorage.removeItem(legacyKey)
    if (v) localStorage.setItem(key, JSON.stringify(v))
    else localStorage.removeItem(key)
    touchIndex(key, !!v)
  } catch { /* storage unavailable */ }
}
/** Fields of `a` that differ from `d`. */
export const diffOf = <A extends object,>(a: A, d: A): Partial<A> => {
  const out: Partial<A> = {}
  for (const k of Object.keys(a) as (keyof A)[]) if (JSON.stringify(a[k]) !== JSON.stringify(d[k])) out[k] = a[k]
  return out
}
/** Rebuild a draft on the current defaults. Legacy full copies are kept only when they were custom edits. */
export const restore = <A extends object,>(saved: Saved<A> | null, defaults: Record<Origin, A>): { scenario: ScenarioName; origin: Origin; assumptions: A } | null => {
  if (!saved || !(saved.origin in defaults)) return null
  const d = defaults[saved.origin]
  if (saved.diff) {
    const assumptions = { ...d, ...saved.diff }
    return { origin: saved.origin, scenario: Object.keys(saved.diff).length ? 'custom' : saved.origin, assumptions }
  }
  const a = saved.assumptions
  // a legacy draft must carry every current field (the schema may have grown); scenario-only drafts take the new defaults
  if (!a || saved.scenario !== 'custom' || !Object.keys(d).every((k) => k in a)) return null
  return { origin: saved.origin, scenario: 'custom', assumptions: a }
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
  /** Back / Forward landed on a URL with different assumptions: take them (null = plain Base). */
  fromUrl: (url: UrlInit | null) => void
  /** Load a saved assumption set as custom edits on Base (undoable like a scenario click). */
  load: (a: A) => void
  /** Take the result of an AssumptionPatch (#98) as custom edits on the current scenario; always undoable. */
  applyPatch: (a: A) => void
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
      if (!s.ticker || !s.assumptions || !s.defaults) return
      const diff = diffOf(s.assumptions, s.defaults[s.origin])
      // nothing to keep on plain Base: drop the draft so Reset also clears storage
      save(model, s.ticker, !Object.keys(diff).length && s.origin === 'base' ? null : { scenario: s.scenario, origin: s.origin, diff }, legacyKey?.(s.ticker))
    }
    return {
      ticker: null, defaults: null, scenario: 'base', origin: 'base', assumptions: null, prev: null,
      init: (ticker, defaults, url) => {
        const cur = get()
        if (cur.ticker === ticker && cur.defaults === defaults) return
        if (cur.ticker === ticker && cur.defaults && cur.assumptions && !url) {
          // same ticker, refetched defaults: keep the user's edits and rebase the untouched fields on the new defaults
          const diff = diffOf(cur.assumptions, cur.defaults[cur.origin])
          set({ defaults, assumptions: { ...defaults[cur.origin], ...diff } })
          return
        }
        const fresh = { ticker, defaults, prev: null }
        if (url) {
          const a = decodeAssumptions(defaults[url.origin] as unknown as Rec, url.diff) as unknown as A
          set({ ...fresh, origin: url.origin, scenario: modified(a, defaults[url.origin]) ? 'custom' : url.origin, assumptions: a })
          return
        }
        const r = restore<A>(loadSaved<A>(model, ticker, legacyKey?.(ticker)), defaults)
        set(r ? { ...fresh, ...r } : { ...fresh, scenario: 'base', origin: 'base', assumptions: { ...defaults.base } })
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
      load: (saved) => {
        const s = get()
        if (!s.defaults) return
        const lost = s.assumptions && modified(s.assumptions, s.defaults[s.origin]) ? { scenario: s.scenario, origin: s.origin, assumptions: s.assumptions } : null
        // fields added to the schema after the scenario was saved take today's Base default
        const a = { ...s.defaults.base, ...saved }
        put({ origin: 'base', scenario: modified(a, s.defaults.base) ? 'custom' : 'base', assumptions: a, prev: lost })
      },
      applyPatch: (patched) => {
        const s = get()
        if (!s.defaults || !s.assumptions) return
        const prev = { scenario: s.scenario, origin: s.origin, assumptions: s.assumptions }
        put({ scenario: modified(patched, s.defaults[s.origin]) ? 'custom' : s.origin, assumptions: patched, prev })
      },
      fromUrl: (url) => {
        const s = get()
        if (!s.defaults) return
        const origin = url?.origin ?? 'base'
        const a = url ? decodeAssumptions(s.defaults[origin] as unknown as Rec, url.diff) as unknown as A : { ...s.defaults.base }
        put({ origin, scenario: modified(a, s.defaults[origin]) ? 'custom' : origin, assumptions: a, prev: null })
      },
      undo: () => { const p = get().prev; if (p) put({ ...p, prev: null }) },
      resetField: (field) => {
        const s = get()
        if (!s.defaults || !s.assumptions) return
        const value = s.defaults[s.origin][field]
        // same invariants as `set` (path length = horizon, converge <= horizon), or the server answers 422
        const a = norm ? norm(s.assumptions, field, value) : { ...s.assumptions, [field]: value }
        put({ assumptions: a, scenario: modified(a, s.defaults[s.origin]) ? 'custom' : s.origin, prev: null })
      },
      reset: () => get().applyScenario('base'),
    }
  })
}

/** DCF invariants the server enforces: converge years <= horizon, custom path length = horizon. Used by edits, resets and URL loads. */
export function normFcff(a: Assumptions, field: keyof Assumptions, value: unknown): Assumptions {
  const n = { ...a, [field]: value } as Assumptions
  if (field === 'horizon_years' && n.margin_converge_years > (value as number)) n.margin_converge_years = value as number
  if (field === 'margin_converge_years' && n.margin_converge_years > n.horizon_years) n.margin_converge_years = n.horizon_years
  if (field === 'horizon_years' && n.growth_path) { // keep the custom path the same length as the horizon
    const len = value as number, gp = n.growth_path.slice(0, len)
    while (gp.length < len) gp.push(gp[gp.length - 1])
    n.growth_path = gp
  }
  return n
}
export const useAssumptions = makeStore<Assumptions, ScenarioSet>('fcff', undefined, normFcff)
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
  /** draw bear / base / bull by the scenario weights and pool them (#88) */
  mix: boolean
  start: (ticker: string) => void
  patch: (p: Partial<Omit<MCState, 'start' | 'patch'>>) => void
}
const MC_EMPTY = { config: null, defaults: null, defaultsKey: null, n: 10000, seed: 42, result: null, ranKey: null, busy: false, error: null, mix: false }
export const useMC = create<MCState>((set) => ({
  ticker: null, ...MC_EMPTY,
  start: (ticker) => set({ ticker, ...MC_EMPTY }),
  patch: (p) => set(p),
}))
