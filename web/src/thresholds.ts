/** Verdict-threshold helpers for the Settings form and the loader (#112). Kept out of component files for fast refresh. */
export const THRESHOLDS_KEY = ['settings', 'verdict'] as const

/** Validation shared by the form and its test: whole or decimal percents, undervalued 0..90, overvalued -90..0, ordered. */
export function parseThresholds(under: string, over: string): { ok: true; under: number; over: number } | { ok: false; error: string } {
  const u = Number(under.trim()), o = Number(over.trim())
  if (under.trim() === '' || over.trim() === '' || !Number.isFinite(u) || !Number.isFinite(o)) return { ok: false, error: 'Enter both thresholds as percentages, e.g. 20 and -20.' }
  if (u < 0 || u > 90) return { ok: false, error: 'Undervalued threshold must be between 0% and 90%.' }
  if (o > 0 || o < -90) return { ok: false, error: 'Overvalued threshold must be between −90% and 0%.' }
  if (u <= o) return { ok: false, error: 'Undervalued threshold must be above the Overvalued threshold, so the Fair band is not empty.' }
  return { ok: true, under: u / 100, over: o / 100 }
}
