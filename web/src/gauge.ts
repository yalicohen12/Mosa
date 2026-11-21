import { bandOfMos, mosOvervalued, mosUndervalued, type Band } from './verdictConfig'

/** Margin-of-safety gauge geometry and threshold behaviour (#68). Pure, so it is tested without rendering. */

/** Price range in which the verdict is Fair: MoS = 1 - price / value, so price = value × (1 - MoS). */
export const fairZone = (value: number): [number, number] => [value * (1 - mosUndervalued()), value * (1 - mosOvervalued())]

export interface GaugeScale { lo: number; hi: number; x: (v: number) => number }
/** One axis for bear, bull, value, price and the fair zone, with a little padding; x() returns 0..100 (percent). */
export function gaugeScale(points: number[]): GaugeScale {
  const lo0 = Math.min(...points), hi0 = Math.max(...points)
  const pad = (hi0 - lo0) * 0.06 || Math.abs(hi0) * 0.05 || 1
  const lo = lo0 - pad, hi = hi0 + pad
  return { lo, hi, x: (v) => ((v - lo) / (hi - lo)) * 100 }
}

/** Hysteresis around the verdict thresholds, in MoS points. Inside this distance of a threshold the band keeps its
 *  previous value, so a drag that hovers on the boundary does not flicker between colours and labels. */
export const HYSTERESIS = 0.005

/** Next band given the previous one: switches only when MoS is clearly past a threshold. */
export function stickyBand(mos: number, prev: Band | null): Band {
  const raw = bandOfMos(mos)
  if (prev == null || raw === prev) return raw
  const near = Math.abs(mos - mosUndervalued()) < HYSTERESIS || Math.abs(mos - mosOvervalued()) < HYSTERESIS
  return near ? prev : raw
}

export const BAND_WORD: Record<Band, string> = { under: 'Undervalued', fair: 'Fair', over: 'Overvalued' }

/** The gap in words, so the gauge never relies on colour: "price 48% above value". */
export function gapText(value: number, price: number): string {
  const r = price / value - 1
  if (Math.abs(r) < 0.005) return 'price about equal to value'
  return `price ${Math.round(Math.abs(r) * 100)}% ${r > 0 ? 'above' : 'below'} value`
}

/** Session-storage key: the reveal plays once per ticker per browser session. */
export const REVEAL_KEY = (ticker: string) => `mosa:gauge-reveal:${ticker.toUpperCase()}`
