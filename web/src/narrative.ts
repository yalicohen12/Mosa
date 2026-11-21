import { fmtPct, fmtUsd } from './format'
import { marketStance } from './reverse'

/** Plain-language sentences for results (#56). Pure functions of the numbers shown, so the words never disagree with
 *  the tables; the tables stay the source of detail. */

export interface ReverseRow { key: string; label: string; implied: number | null; current: number; note?: string }

// sentence case without breaking acronyms ("WACC" stays, "Revenue growth" -> "revenue growth")
const lower = (s: string) => (/^[A-Z][a-z]/.test(s) ? s.charAt(0).toLowerCase() + s.slice(1) : s)

/** One sentence on what the price implies: the first solvable assumption, or why none can explain the price alone. */
export function reverseStory(price: number | null, rows: ReverseRow[]): string | null {
  if (price == null) return null
  const p = fmtUsd(price)
  if (!rows.length) return `No reverse solve is available for the ${p} price.`
  const solved = rows.find((r) => r.implied != null)
  if (!solved || solved.implied == null) {
    const why = rows.find((r) => r.note)?.note
    return `No single assumption within its allowed range reproduces the ${p} price${why ? ` (for example, ${why})` : ''}; closing the gap takes several changes at once.`
  }
  const stance = marketStance(solved.key, solved.implied - solved.current)
  const tail = stance === 'same' ? 'about what you assume.' : `so the market is ${stance === 'more' ? 'more' : 'less'} optimistic than you on this.`
  return `On its own, the ${p} price implies ${lower(solved.label)} of ${fmtPct(solved.implied)} against your ${fmtPct(solved.current)}, ${tail}`
}

export interface MCStoryInput { n: number; prob_above_price: number | null; price: number | null; percentiles: Partial<Record<string, number>> }

/** The Monte Carlo result in two sentences: how often value beat the price, and how bad a bad case is. */
export function mcStory(r: MCStoryInput): string | null {
  if (r.price == null || r.prob_above_price == null) return null
  const n = r.n.toLocaleString('en-US')
  const first = `Under your ranges, value came out above the ${fmtUsd(r.price)} price in ${fmtPct(r.prob_above_price, 0)} of ${n} simulations.`
  const p10 = r.percentiles.p10
  if (p10 == null) return first
  const gap = p10 / r.price - 1
  const second = gap >= 0
    ? `Even a bad case (the 10th percentile, ${fmtUsd(p10)}) is above the price.`
    : `In a bad case (the 10th percentile) value is ${fmtUsd(p10)}, ${fmtPct(-gap, 0)} below the price.`
  return `${first} ${second}`
}
