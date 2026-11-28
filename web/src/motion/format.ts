const MINUS = '−' // true minus sign (plan 06 4)
const cache = new Map<string, Intl.NumberFormat>()
/** Cached Intl formatter with a true minus sign and no "-0": `fmtIntl(-0.001, {maximumFractionDigits: 2}) === '0'`. */
export function fmtIntl(n: number, o: Intl.NumberFormatOptions = {}): string {
  const k = JSON.stringify(o)
  let f = cache.get(k)
  if (!f) cache.set(k, (f = new Intl.NumberFormat('en-US', o)))
  const s = f.format(Math.abs(n))
  return n < 0 && /[1-9]/.test(s) ? MINUS + s : s
}
