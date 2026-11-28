import type { TickerHit } from './api/types'

/**
 * Ticker to open when Enter is pressed. Results that are still loading, or belong to an older query
 * (`settled` false), must not win over what the user typed (issue #93).
 */
export function pickTicker(typed: string, hits: TickerHit[] | undefined, settled: boolean): string {
  const t = typed.trim().toUpperCase()
  if (!t) return ''
  const exact = hits?.find((h) => h.ticker === t)
  if (exact) return exact.ticker
  return settled && hits?.[0] ? hits[0].ticker : t
}
