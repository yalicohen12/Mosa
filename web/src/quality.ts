import type { QualityScore } from './api/types'

/** Fixed decimals with a true minus; a dash for a value that could not be computed. */
export const num = (v: number | null | undefined, dp = 2) => (v == null ? '–' : v.toFixed(dp).replace('-', '−'))

/** The headline of a quality score: never a zero for a score that could not be computed (#105). */
export function scoreText(s: QualityScore): string {
  if (s.score == null) return 'not computed'
  if (s.name === 'Piotroski') return `${s.score} of ${s.out_of ?? 9}`
  return num(s.score)
}
