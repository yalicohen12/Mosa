import type { Assumptions, RIAssumptions } from './api/types'

/** Local WACC for the terminal-growth slider hint only; the server is authoritative. */
function waccHint(a: Assumptions) {
  if (a.wacc_override != null) return a.wacc_override
  const ke = a.risk_free + a.beta * a.equity_risk_premium + a.specific_premium
  return (1 - a.debt_weight) * ke + a.debt_weight * a.cost_of_debt_pretax * (1 - a.tax_rate)
}

export function bounds(
  field: keyof Assumptions,
  limits: Record<string, [number, number]>,
  a: Assumptions,
  minSpread = 0.005,
): [number, number] {
  let [lo, hi] = limits[field] ?? [-Infinity, Infinity]
  if (field === 'terminal_growth' && a.terminal_method === 'gordon') hi = Math.min(hi, a.risk_free, waccHint(a) - minSpread)
  if (field === 'margin_converge_years') hi = Math.min(hi, a.horizon_years)
  return [lo, Math.max(lo, hi)]
}

export const clamp = (v: number, [lo, hi]: [number, number]) => Math.min(hi, Math.max(lo, v))
/** The value sits outside its (possibly dynamic) bounds, so the server will reject it (#168). */
export const outOfBounds = (v: number, [lo, hi]: [number, number]) => v < lo - 1e-9 || v > hi + 1e-9

/** Slider limits for the residual-income panel (the /company response carries none for RI). */
export const RI_LIMITS: Record<string, [number, number]> = {
  roe_start: [-0.1, 0.4], roe_end: [0.02, 0.35], payout: [0, 0.95], cost_of_equity: [0.04, 0.2],
  terminal_growth: [-0.02, 0.06], persistence: [0, 1], horizon_years: [5, 10], risk_free: [0, 0.1],
}
/** terminal growth must stay <= risk-free and at least `minSpread` below Ke. */
export function riBounds(field: keyof RIAssumptions, a: RIAssumptions, minSpread = 0.01): [number, number] {
  let [lo, hi] = RI_LIMITS[field] ?? [-Infinity, Infinity]
  if (field === 'terminal_growth') hi = Math.min(hi, a.risk_free, a.cost_of_equity - minSpread)
  if (field === 'cost_of_equity') lo = Math.max(lo, a.terminal_growth + minSpread)
  return [lo, Math.max(lo, hi)]
}
/** Per-year growth-path bounds when the API payload predates `limits.growth_path` (mirrors app/engine/schemas.py LIMITS). */
export const GROWTH_PATH_LIMITS: [number, number] = [-0.5, 1.0]
