import type { Assumptions } from './api/types'
import { fmtPct } from './format'

type WaccInputs = Pick<Assumptions, 'risk_free' | 'beta' | 'equity_risk_premium' | 'specific_premium' | 'cost_of_debt_pretax' | 'debt_weight' | 'tax_rate'>

/** The live WACC calculation in words, mirroring Assumptions.wacc in app/engine/schemas.py. `wacc` is the server's
 *  number; the parts are recomputed here only to show where it comes from. */
export function waccBreakdown(a: WaccInputs, wacc: number): string {
  const sp = a.specific_premium
  const ke = a.risk_free + a.beta * a.equity_risk_premium + sp
  const e = 1 - a.debt_weight
  const kd = a.cost_of_debt_pretax * (1 - a.tax_rate)
  const keText = `${fmtPct(a.risk_free, 2)} + ${a.beta.toFixed(2)} × ${fmtPct(a.equity_risk_premium, 2)}${sp ? ` + ${fmtPct(sp, 2)}` : ''} = ${fmtPct(ke, 2)}`
  return `cost of equity ${keText}; WACC = ${fmtPct(e, 0)} × ${fmtPct(ke, 2)} + ${fmtPct(a.debt_weight, 0)} × ${fmtPct(a.cost_of_debt_pretax, 2)} × (1 − ${fmtPct(a.tax_rate, 0)}) = ${fmtPct(wacc, 2)} (after-tax cost of debt ${fmtPct(kd, 2)}).`
}
