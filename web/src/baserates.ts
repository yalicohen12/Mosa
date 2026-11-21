import type { Assumptions } from './api/types'

/**
 * Where `v` sits in a distribution given as its p1..p99 quantiles, as a percentile in [0, 100]:
 * 0 means below p1, 100 above p99. Linear between quantiles; on a flat run (many identical values, e.g. 0% capex)
 * the midpoint of the run, so a value equal to a common level reads as "middle of them", not "above all of them".
 */
export function percentileRank(v: number, q: readonly number[]): number {
  const n = q.length
  if (!n || !Number.isFinite(v)) return NaN
  if (v < q[0]) return 0
  if (v > q[n - 1]) return 100
  let lo = 0
  while (lo < n && q[lo] < v) lo++
  let hi = lo
  while (hi < n && q[hi] === v) hi++
  if (hi > lo) return (lo + 1 + hi) / 2 // ties at positions lo+1..hi (quantile i is the (i+1)th percentile)
  const i = lo - 1 // q[i] < v < q[i+1]
  return i + 1 + (v - q[i]) / (q[i + 1] - q[i])
}

/** "higher than 82% of", with the ends stated as bounds rather than as false precision. */
export function rankPhrase(pct: number): string {
  if (!Number.isFinite(pct)) return ''
  if (pct < 1) return 'lower than 99% of'
  if (pct > 99) return 'higher than 99% of'
  return `higher than ${Math.round(pct)}% of`
}

/** Revenue growth by forecast year, as the engine applies it: the custom path, or a linear fade from year 1 to the final year. */
export function growthByYear(a: Assumptions): number[] {
  if (a.growth_path?.length) return a.growth_path
  const end = a.revenue_growth_end ?? a.terminal_growth, n = a.horizon_years
  return Array.from({ length: n }, (_, t) => a.revenue_growth_y1 + (end - a.revenue_growth_y1) * t / Math.max(n - 1, 1))
}

/** Compound annual revenue growth over the first `years` forecast years (fewer if the horizon is shorter). */
export function forecastCagr(a: Assumptions, years = 5): number {
  const g = growthByYear(a).slice(0, years)
  if (!g.length) return NaN
  const growth = g.reduce((acc, x) => acc * (1 + x), 1)
  return growth > 0 ? growth ** (1 / g.length) - 1 : -1
}
