import type { Reliability } from './api/types'
import { fmtUsd } from './format'
import { MOS_OVERVALUED, MOS_UNDERVALUED } from './verdictConfig'

export type VerdictKind = 'under' | 'fair' | 'over' | 'nm'
export interface Verdict {
  kind: VerdictKind
  mos: number | null
  upside: number | null
  /** reliability is 'low': show the verdict with a visible caveat */
  low: boolean
  /** why there is no verdict (kind 'nm') or why confidence is low */
  reasons: string[]
}
export const VERDICT_LABEL: Record<VerdictKind, string> = { under: 'Undervalued', fair: 'Fair', over: 'Overvalued', nm: 'Not meaningful for this company' }

const round = (x: number) => Math.round(x * 1e9) / 1e9 // 1 - 80/100 is 0.19999999999999996; thresholds are inclusive

export function verdictOf(price: number | null | undefined, value: number | null | undefined, rel?: Reliability | null): Verdict {
  const reasons = rel?.reasons ?? []
  if (rel?.level === 'unusable') return { kind: 'nm', mos: null, upside: null, low: false, reasons: reasons.length ? reasons : ['The underlying data is too weak.'] }
  if (price == null || value == null || !(price > 0) || !(value > 0)) return { kind: 'nm', mos: null, upside: null, low: false, reasons: ['No positive base value to compare with the price.'] }
  const mos = round(1 - price / value)
  const kind: VerdictKind = mos >= MOS_UNDERVALUED ? 'under' : mos <= MOS_OVERVALUED ? 'over' : 'fair'
  return { kind, mos, upside: round(value / price - 1), low: rel?.level === 'low', reasons: rel?.level === 'low' ? reasons : [] }
}

export interface Implied { noun: string; implied: number; current: number }
const pct0 = (x: number) => `${Math.round(x * 100)}%`

/** One plain sentence from the numbers; `who` is "our base value" / "your value". Pure, so it is unit-tested. */
export function explain(price: number, value: number, who: string, implied?: Implied | null): string {
  const gap = price / value - 1
  const rel = Math.abs(gap) < 0.01 ? 'about equal to' : gap > 0 ? `${pct0(gap)} above` : `${pct0(-gap)} below`
  const head = `At ${fmtUsd(price)} the price is ${rel} ${who} of ${fmtUsd(value)}`
  if (!implied) return `${head}.`
  const mine = who.startsWith('your') ? 'your' : 'our'
  return `${head}; the market is pricing in about ${pct0(implied.implied)} ${implied.noun} vs ${mine} ${pct0(implied.current)}.`
}
