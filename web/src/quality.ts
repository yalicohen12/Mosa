import { rankPhrase } from './baserates'
import type { PeerRank, QualityScore } from './api/types'

/** Fixed decimals with a true minus; a dash for a value that could not be computed. */
export const num = (v: number | null | undefined, dp = 2) => (v == null ? '–' : v.toFixed(dp).replace('-', '−'))

/** The headline of a quality score: never a zero for a score that could not be computed (#105). */
export function scoreText(s: QualityScore): string {
  if (s.score == null) return 'not computed'
  if (s.name === 'Piotroski') return `${s.score} of ${s.out_of ?? 9}`
  return num(s.score)
}

/** "Z'' 3.20 is higher than 53% of 130 US filers in SIC 35xx (median 2.68)": text, so the rank never relies on colour. */
export function peerSentence(label: string, r: PeerRank, dp: number): string {
  const med = r.median.toFixed(dp).replace('-', '−')
  return `${label} ${r.score.toFixed(dp).replace('-', '−')} is ${rankPhrase(r.percentile * 100)} ${r.n} ${r.group} (median ${med}).`
}
