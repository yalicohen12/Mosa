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

/** One reverse solve, as the Monte Carlo breakevens and the reverse DCF both return it. */
export interface Breakeven { key: string; label: string; unit: 'pct' | 'x'; implied: number | null; current: number }

/** Width of each assumption's slider (server LIMITS / RI_LIMITS): distances are compared as a share of it, so a 1 pt
 *  move in WACC (range 22 pt) counts for more than a 1 pt move in year-1 growth (range 90 pt). */
const SPAN: Record<string, number> = {
  revenue_growth_y1: 0.9, ebit_margin_target: 1.8, wacc: 0.22, terminal_growth: 0.08, exit_ebitda_multiple: 38, capex_pct_rev: 0.4,
  roe_start: 1.1, roe_end: 0.7, payout: 0.95, cost_of_equity: 0.22,
}
const fmtB = (v: number, u: 'pct' | 'x') => (u === 'x' ? `${v.toFixed(1)}x` : fmtPct(v))

/** "What would change my mind" (#99): for each assumption, the level at which the value equals the price, as a sentence,
 *  closest first (the smallest move as a share of the slider range is the most fragile assumption). Assumptions that
 *  cannot close the gap on their own are named together in one last sentence. Empty when there is no price. */
export function changeMyMind(price: number | null, rows: Breakeven[]): string[] {
  if (price == null || !rows.length) return []
  const p = fmtUsd(price)
  const solved = rows.flatMap((r) => (r.implied == null ? [] : [{ r, implied: r.implied, d: Math.abs(r.implied - r.current) / (SPAN[r.key] ?? 1) }]))
    .sort((a, b) => a.d - b.d)
  const out = solved.map(({ r, implied }) => {
    const move = implied - r.current
    if (Math.abs(move) < (r.unit === 'x' ? 0.05 : 0.0005)) return `${r.label} is already at the level the ${p} price implies (${fmtB(implied, r.unit)}).`
    const dir = move > 0 ? 'rose' : 'fell'
    const by = r.unit === 'x' ? `${Math.abs(move).toFixed(1)}x` : `${(Math.abs(move) * 100).toFixed(1)} pt`
    return `The value would match the ${p} price if ${lower(r.label)} ${dir} from your ${fmtB(r.current, r.unit)} to ${fmtB(implied, r.unit)} (${by}).`
  })
  const none = rows.filter((r) => r.implied == null).map((r) => lower(r.label))
  if (none.length) out.push(`No change in ${none.length > 1 ? `${none.slice(0, -1).join(', ')} or ${none[none.length - 1]}` : none[0]} alone, within its allowed range, closes the gap.`)
  return out
}
