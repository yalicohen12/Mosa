import { type Band, bandOfMos, bandOfUpside } from './verdictConfig'

const nf0 =new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const dash = '–'
const MINUS = '−' // true minus sign (plan 06 4)
export const fmtM = (n: number | null | undefined) =>
  n == null ? dash : n < 0 ? `(${nf0.format(-n)})` : nf0.format(n)
export const fmtPct = (n: number | null | undefined, dp = 1) =>
  n == null ? dash : `${(n * 100).toFixed(dp)}%`
export const fmtSignedPct = (n: number | null | undefined, dp = 1) =>
  n == null ? dash : `${n > 0 ? '+' : ''}${(n * 100).toFixed(dp)}%`
/** Dollars with the sign in front of the symbol; values that round to zero lose the sign (no "-$0.00"). */
export const fmtUsd = (n: number | null | undefined, dp = 2) => {
  if (n == null) return dash
  const s = Math.abs(n).toFixed(dp)
  return `${n < 0 && +s !== 0 ? MINUS : ''}$${s}`
}
export const fmtX = (n: number | null | undefined) => (n == null ? dash : `${n.toFixed(1)}x`)
// $M -> compact ($B / $T)
export const fmtBig = (m: number | null | undefined) => {
  if (m == null) return dash
  const a = Math.abs(m), s = m < 0 ? MINUS : ''
  return a >= 1e6 ? `${s}$${(a / 1e6).toFixed(2)}T` : a >= 1e3 ? `${s}$${(a / 1e3).toFixed(1)}B` : `${s}$${a.toFixed(0)}M`
}

const BAND_CLASS: Record<Band, string> = { under: 'text-undervalued', fair: '', over: 'text-overvalued' }
/** Valuation colour from an upside: blue when cheap, orange when expensive, neutral in between (never red/green).
 *  Uses the verdict bands (verdictConfig), so a value is never blue while the verdict says Fair. */
export const upsideClass = (u: number | null | undefined) => (u == null ? '' : BAND_CLASS[bandOfUpside(u)])
/** Same colour from a margin of safety (1 - price / value). */
export const mosClass = (m: number | null | undefined) => (m == null ? '' : BAND_CLASS[bandOfMos(m)])
