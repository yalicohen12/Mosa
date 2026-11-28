import { create } from 'zustand'

/** Verdict thresholds on margin of safety, MoS = 1 - price / value. Defaults are ±20%; the user can change them on
 *  the Settings page (#112, stored in mosa.db) and they load at startup. Display bands for orientation, not advice. */
export const DEFAULT_MOS_UNDERVALUED = 0.2 // MoS >= +20%: Undervalued
export const DEFAULT_MOS_OVERVALUED = -0.2 // MoS <= -20%: Overvalued; in between: Fair

export interface Thresholds { under: number; over: number; custom: boolean }
/** Current thresholds. Components that show a band subscribe (useThresholds) so a change re-renders them. */
export const useThresholds = create<Thresholds>(() => ({ under: DEFAULT_MOS_UNDERVALUED, over: DEFAULT_MOS_OVERVALUED, custom: false }))
export const setThresholds = (under: number, over: number, custom: boolean) => useThresholds.setState({ under, over, custom })
export const mosUndervalued = () => useThresholds.getState().under
export const mosOvervalued = () => useThresholds.getState().over

export type Band = 'under' | 'fair' | 'over'
const round = (x: number) => Math.round(x * 1e9) / 1e9 // 1 - 80/100 is 0.19999999999999996; thresholds are inclusive
/** Valuation band of a margin of safety. The verdict and every blue/orange value colour use this, so they never disagree. */
export const bandOfMos = (mos: number): Band => {
  const m = round(mos)
  return m >= mosUndervalued() ? 'under' : m <= mosOvervalued() ? 'over' : 'fair'
}
/** Same band from an upside (value / price - 1): MoS = 1 - 1 / (1 + upside), so +20% MoS is +25% upside and -20% MoS is about -16.7%. */
export const bandOfUpside = (u: number): Band => (u <= -1 ? 'over' : bandOfMos(1 - 1 / (1 + u)))
