import { create } from 'zustand'
import type { ScenarioWeights } from './api/types'

/** Bear / base / bull probabilities (#88), per ticker. The server's default is 25 / 50 / 25 (schemas.ScenarioWeights);
 *  the scenario-weighted figure and the Monte Carlo scenario mix read the user's weights. */
export const DEFAULT_WEIGHTS: ScenarioWeights = { bear: 0.25, base: 0.5, bull: 0.25 }
export type WeightKey = keyof ScenarioWeights
export const WEIGHT_KEYS: WeightKey[] = ['bear', 'base', 'bull']

export const useScenarioWeights = create<{ byTicker: Record<string, ScenarioWeights>; set: (ticker: string, w: ScenarioWeights) => void }>((set) => ({
  byTicker: {},
  set: (ticker, w) => set((s) => ({ byTicker: { ...s.byTicker, [ticker]: w } })),
}))

export function useWeights(ticker: string): [ScenarioWeights, (w: ScenarioWeights) => void] {
  const w = useScenarioWeights((s) => s.byTicker[ticker] ?? DEFAULT_WEIGHTS)
  const set = useScenarioWeights((s) => s.set)
  return [w, (n: ScenarioWeights) => set(ticker, n)]
}

export const isDefaultWeights = (w: ScenarioWeights) => WEIGHT_KEYS.every((k) => Math.abs(w[k] - DEFAULT_WEIGHTS[k]) < 1e-9)

/** Probability-weighted value of the three scenarios. */
export const weightedValue = (sv: Record<WeightKey, number>, w: ScenarioWeights) => WEIGHT_KEYS.reduce((acc, k) => acc + w[k] * sv[k], 0)

/** Set one weight (0..1) and rescale the other two in proportion so the three still add to 1; when the other two are
 *  both zero they share the remainder equally. Stored in whole percent so the inputs never show 33.333...%. */
export function setWeight(w: ScenarioWeights, key: WeightKey, value: number): ScenarioWeights {
  const v = Math.round(Math.min(1, Math.max(0, value)) * 100)
  const others = WEIGHT_KEYS.filter((k) => k !== key)
  const rest = 100 - v
  const otherSum = others.reduce((a, k) => a + w[k], 0)
  const a = otherSum > 0 ? Math.round((rest * w[others[0]]) / otherSum) : Math.round(rest / 2)
  const out = { [key]: v, [others[0]]: a, [others[1]]: rest - a } as Record<WeightKey, number>
  return { bear: out.bear / 100, base: out.base / 100, bull: out.bull / 100 }
}
