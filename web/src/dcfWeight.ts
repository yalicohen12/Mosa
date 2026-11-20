import { create } from 'zustand'

export const DEFAULT_DCF_WEIGHT = 0.5

/** DCF (or RI) weight in the Relative tab's mix, per ticker, kept outside the tab so it survives tab switches. */
export const useDcfWeights = create<{ byTicker: Record<string, number>; set: (ticker: string, w: number) => void }>((set) => ({
  byTicker: {},
  set: (ticker, w) => set((s) => ({ byTicker: { ...s.byTicker, [ticker]: w } })),
}))

export function useDcfWeight(ticker: string): [number, (w: number) => void] {
  const w = useDcfWeights((s) => s.byTicker[ticker] ?? DEFAULT_DCF_WEIGHT)
  const set = useDcfWeights((s) => s.set)
  return [w, (n: number) => set(ticker, n)]
}

/** The API puts all weight on one side when the other is missing (dcf_weight 0 or 1). Only that is a fallback worth
 *  saying; a response for an older slider position (stale while dragging) is not. */
export const isWeightFallback = (used: number | null | undefined, requested: number, stale: boolean) =>
  !stale && used != null && (used === 0 || used === 1) && used !== requested
