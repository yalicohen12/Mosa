import type { RoicTree } from './api/types'
import { fmtPct } from './format'

/** Same threshold as app/engine/roic.py GAP_WARN: warn when forecast growth beats sustainable growth by > 3 points. */
export const GAP_WARN = 0.03

export interface GrowthCheck { gap: number; warn: boolean; sentence: string }

/** Your forecast growth against what the company's own reinvestment and returns can fund (#118). Pure, so it is tested. */
export function growthCheck(t: Pick<RoicTree, 'sustainable_growth' | 'reinvestment_rate_3y' | 'roic'>, forecastGrowth: number | null): GrowthCheck | null {
  const s = t.sustainable_growth
  if (s == null || forecastGrowth == null || !Number.isFinite(forecastGrowth)) return null
  const gap = forecastGrowth - s
  const base = `Reinvesting ${fmtPct(t.reinvestment_rate_3y, 0)} of operating profit at a ${fmtPct(t.roic, 0)} return funds about ${fmtPct(s, 1)} growth a year.`
  if (gap > GAP_WARN) {
    return { gap, warn: true, sentence: `${base} Your forecast grows revenue ${fmtPct(forecastGrowth, 1)} a year for the first five years, ${fmtPct(gap, 1)} more: it assumes more reinvestment or higher returns on new capital than the filings show.` }
  }
  return { gap, warn: false, sentence: `${base} Your forecast of ${fmtPct(forecastGrowth, 1)} a year is within reach of that.` }
}
