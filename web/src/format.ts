import { type Band, bandOfMos, bandOfUpside } from './verdictConfig'

const nf0 =new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const dash = '–'
const MINUS = '−' // true minus sign (plan 06 4)
/** $M in accounting style; values that round to zero print "0" (never "(0)" or "-0"). */
export const fmtM = (n: number | null | undefined) => {
  if (n == null) return dash
  const r = Math.round(n)
  return r === 0 ? '0' : r < 0 ? `(${nf0.format(-r)})` : nf0.format(r)
}
/** Percent with a true minus; values that round to zero lose the sign (no "-0.0%"). */
export const fmtPct = (n: number | null | undefined, dp = 1) => {
  if (n == null) return dash
  const s = Math.abs(n * 100).toFixed(dp)
  return `${n < 0 && +s !== 0 ? MINUS : ''}${s}%`
}
export const fmtSignedPct = (n: number | null | undefined, dp = 1) => {
  if (n == null) return dash
  const s = Math.abs(n * 100).toFixed(dp)
  return `${+s === 0 ? '' : n > 0 ? '+' : MINUS}${s}%`
}
/** Dollars with the sign in front of the symbol; values that round to zero lose the sign (no "-$0.00"). */
export const fmtUsd = (n: number | null | undefined, dp = 2) => {
  if (n == null) return dash
  const s = Math.abs(n).toFixed(dp)
  return `${n < 0 && +s !== 0 ? MINUS : ''}$${s}`
}
export const fmtX = (n: number | null | undefined) => (n == null ? dash : `${n.toFixed(1)}x`)
// $M -> compact ($B / $T). The unit is picked after rounding, so 999,960M is "$1.00T", not "$1000.0B".
export const fmtBig = (m: number | null | undefined) => {
  if (m == null) return dash
  const a = Math.abs(m)
  const [txt, unit] = +a.toFixed(0) < 1e3 ? [a.toFixed(0), 'M'] : +(a / 1e3).toFixed(1) < 1e3 ? [(a / 1e3).toFixed(1), 'B'] : [(a / 1e6).toFixed(2), 'T']
  return `${m < 0 && +txt !== 0 ? MINUS : ''}$${txt}${unit}`
}

const BAND_CLASS: Record<Band, string> = { under: 'text-undervalued', fair: '', over: 'text-overvalued' }
/** Valuation colour from an upside: blue when cheap, orange when expensive, neutral in between (never red/green).
 *  Uses the verdict bands (verdictConfig), so a value is never blue while the verdict says Fair. */
export const upsideClass = (u: number | null | undefined) => (u == null ? '' : BAND_CLASS[bandOfUpside(u)])
/** Same colour from a margin of safety (1 - price / value). */
export const mosClass = (m: number | null | undefined) => (m == null ? '' : BAND_CLASS[bandOfMos(m)])
