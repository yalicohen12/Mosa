import type { Assumptions } from './api/types'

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
