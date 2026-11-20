import { create } from 'zustand'
import type { Assumptions, MCConfig, MCResult, RIAssumptions, RIScenarioSet, ScenarioSet } from './api/types'

export type ScenarioName = 'bear' | 'base' | 'bull' | 'custom'

interface State {
  ticker: string | null
  defaults: ScenarioSet | null
  scenario: ScenarioName
  origin: 'bear' | 'base' | 'bull' // scenario whose values are the per-field "default"
  assumptions: Assumptions | null
  init: (ticker: string, defaults: ScenarioSet) => void
  set: <K extends keyof Assumptions>(field: K, value: Assumptions[K]) => void
  applyScenario: (s: 'bear' | 'base' | 'bull') => void
  resetField: (field: keyof Assumptions) => void
  reset: () => void
}

export const useAssumptions = create<State>((set, get) => ({
  ticker: null,
  defaults: null,
  scenario: 'base',
  origin: 'base',
  assumptions: null,
  init: (ticker, defaults) => {
    if (get().ticker === ticker && get().defaults === defaults) return
    set({ ticker, defaults, scenario: 'base', origin: 'base', assumptions: { ...defaults.base } })
  },
  set: (field, value) =>
    set((s) => {
      if (!s.assumptions) return s
      const a = { ...s.assumptions, [field]: value }
      if (field === 'horizon_years' && a.margin_converge_years > (value as number)) a.margin_converge_years = value as number
      if (field === 'horizon_years' && a.growth_path) { // keep the custom path the same length as the horizon
        const n = value as number, gp = a.growth_path.slice(0, n)
        while (gp.length < n) gp.push(gp[gp.length - 1])
        a.growth_path = gp
      }
      return { assumptions: a, scenario: 'custom' }
    }),
  applyScenario: (name) =>
    set((s) => (s.defaults ? { scenario: name, origin: name, assumptions: { ...s.defaults[name] } } : s)),
  resetField: (field) =>
    set((s) => {
      if (!s.defaults || !s.assumptions) return s
      return { assumptions: { ...s.assumptions, [field]: s.defaults[s.origin][field] }, scenario: 'custom' }
    }),
  reset: () => get().applyScenario('base'),
}))

// ---- Residual-income assumptions (financials); per-model, persisted per ticker in localStorage ----
interface RIState {
  ticker: string | null
  defaults: RIScenarioSet | null
  scenario: ScenarioName
  origin: 'bear' | 'base' | 'bull'
  assumptions: RIAssumptions | null
  init: (ticker: string, defaults: RIScenarioSet) => void
  set: <K extends keyof RIAssumptions>(field: K, value: RIAssumptions[K]) => void
  applyScenario: (s: 'bear' | 'base' | 'bull') => void
  resetField: (field: keyof RIAssumptions) => void
  reset: () => void
}
const riKey = (t: string) => `ri-assumptions:${t}`
export const loadRI = (t: string): { scenario: ScenarioName; origin: 'bear' | 'base' | 'bull'; assumptions: RIAssumptions } | null => {
  try { return JSON.parse(localStorage.getItem(riKey(t)) ?? 'null') } catch { return null }
}
const saveRI = (s: RIState) => {
  try { if (s.ticker && s.assumptions) localStorage.setItem(riKey(s.ticker), JSON.stringify({ scenario: s.scenario, origin: s.origin, assumptions: s.assumptions })) } catch { /* storage unavailable */ }
}
export const useRI = create<RIState>((set, get) => {
  const put = (p: Partial<RIState>) => { set(p); saveRI(get()) }
  return {
    ticker: null, defaults: null, scenario: 'base', origin: 'base', assumptions: null,
    init: (ticker, defaults) => {
      if (get().ticker === ticker && get().defaults === defaults) return
      const saved = loadRI(ticker)
      // saved values only apply when they carry every current field (schema may have grown)
      const ok = saved && Object.keys(defaults.base).every((k) => k in saved.assumptions)
      set({ ticker, defaults, scenario: ok ? saved.scenario : 'base', origin: ok ? saved.origin : 'base', assumptions: ok ? saved.assumptions : { ...defaults.base } })
    },
    set: (field, value) => { const s = get(); if (s.assumptions) put({ assumptions: { ...s.assumptions, [field]: value }, scenario: 'custom' }) },
    applyScenario: (name) => { const s = get(); if (s.defaults) put({ scenario: name, origin: name, assumptions: { ...s.defaults[name] } }) },
    resetField: (field) => {
      const s = get()
      if (s.defaults && s.assumptions) put({ assumptions: { ...s.assumptions, [field]: s.defaults[s.origin][field] }, scenario: 'custom' })
    },
    reset: () => get().applyScenario('base'),
  }
})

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
