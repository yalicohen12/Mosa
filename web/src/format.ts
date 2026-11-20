const nf0 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const dash = '–'
export const fmtM = (n: number | null | undefined) =>
  n == null ? dash : n < 0 ? `(${nf0.format(-n)})` : nf0.format(n)
export const fmtPct = (n: number | null | undefined, dp = 1) =>
  n == null ? dash : `${(n * 100).toFixed(dp)}%`
export const fmtSignedPct = (n: number | null | undefined, dp = 1) =>
  n == null ? dash : `${n > 0 ? '+' : ''}${(n * 100).toFixed(dp)}%`
export const fmtUsd = (n: number | null | undefined, dp = 2) => (n == null ? dash : `$${n.toFixed(dp)}`)
export const fmtX = (n: number | null | undefined) => (n == null ? dash : `${n.toFixed(1)}x`)
// $M -> compact ($B / $T)
export const fmtBig = (m: number | null | undefined) => {
  if (m == null) return dash
  const a = Math.abs(m), s = m < 0 ? '-' : ''
  return a >= 1e6 ? `${s}$${(a / 1e6).toFixed(2)}T` : a >= 1e3 ? `${s}$${(a / 1e3).toFixed(1)}B` : `${s}$${a.toFixed(0)}M`
}

export const UP_THRESHOLD = 0.15
export const DOWN_THRESHOLD = -0.15
export const upsideClass = (u: number | null | undefined) =>
  u == null ? '' : u >= UP_THRESHOLD ? 'pos' : u <= DOWN_THRESHOLD ? 'neg' : ''
