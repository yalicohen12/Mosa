/** Default verdict thresholds on margin of safety, MoS = 1 - price / value. One place to change them.
 *  They are display defaults for orientation, not investment advice. */
export const MOS_UNDERVALUED = 0.2 // MoS >= +20%: Undervalued
export const MOS_OVERVALUED = -0.2 // MoS <= -20%: Overvalued; in between: Fair

export type Band = 'under' | 'fair' | 'over'
const round = (x: number) => Math.round(x * 1e9) / 1e9 // 1 - 80/100 is 0.19999999999999996; thresholds are inclusive
/** Valuation band of a margin of safety. The verdict and every blue/orange value colour use this, so they never disagree. */
export const bandOfMos = (mos: number): Band => {
  const m = round(mos)
  return m >= MOS_UNDERVALUED ? 'under' : m <= MOS_OVERVALUED ? 'over' : 'fair'
}
/** Same band from an upside (value / price - 1): MoS = 1 - 1 / (1 + upside), so +20% MoS is +25% upside and -20% MoS is about -16.7%. */
export const bandOfUpside = (u: number): Band => (u <= -1 ? 'over' : bandOfMos(1 - 1 / (1 + u)))
