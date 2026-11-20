/** Default verdict thresholds on margin of safety, MoS = 1 - price / value. One place to change them.
 *  They are display defaults for orientation, not investment advice. */
export const MOS_UNDERVALUED = 0.2 // MoS >= +20%: Undervalued
export const MOS_OVERVALUED = -0.2 // MoS <= -20%: Overvalued; in between: Fair
