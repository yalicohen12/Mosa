/** Reverse valuation in words. A higher implied growth, margin or ROE means the price assumes more than you do; for a
 *  discount rate it is the other way round (a lower implied WACC is the market being more optimistic). */
const LOWER_IS_OPTIMISTIC = new Set(['wacc', 'cost_of_equity'])

export type Stance = 'more' | 'less' | 'same'
export const STANCE_TEXT: Record<Stance, string> = { more: 'market more optimistic', less: 'market less optimistic', same: 'about the same' }

/** `delta` is implied minus yours, in percentage points. */
export function marketStance(key: string, delta: number): Stance {
  if (Math.abs(delta) < 0.005) return 'same'
  const higher = delta > 0
  return higher !== LOWER_IS_OPTIMISTIC.has(key) ? 'more' : 'less'
}
