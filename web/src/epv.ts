import type { ValuationResult } from './api/types'
import { fmtPct, fmtUsd } from './format'

/** The sentence under the bar: how much of the price pays for today's earnings and how much for growth (#87). */
export function epvSentence(r: ValuationResult): string | null {
  const e = r.epv
  if (!e) return null
  const today = `Today's earnings, if they never grew, are worth ${fmtUsd(e.epv_per_share)} a share (median ${fmtPct(e.norm_margin)} EBIT margin over up to seven years).`
  if (r.price == null || e.price_growth_share == null) return today
  if (e.epv_per_share <= 0) return `${today} They do not cover the net debt, so the whole ${fmtUsd(r.price)} price is a bet on growth or a recovery.`
  if (e.price_growth_share <= 0) return `${today} The ${fmtUsd(r.price)} price is below that: you pay nothing for growth.`
  return `${today} At ${fmtUsd(r.price)}, about ${fmtPct(e.price_growth_share, 0)} of the price pays for growth; the DCF credits ${fmtUsd(e.growth_value_per_share)} a share to growth.`
}
