// Compact, shareable encoding of "which assumptions differ from a scenario" for the query string.
// ?s=bull&a=wacc_override:0.09;tax_rate:0.2;growth_path:0.1_0.09_0.08   (n = null, 1/0 = booleans, _ separates array items)
type Val = number | boolean | string | null | number[]
export type Rec = Record<string, Val>
export type Origin = 'bear' | 'base' | 'bull'

const same = (x: Val, y: Val): boolean => {
  if (Array.isArray(x) || Array.isArray(y)) return Array.isArray(x) && Array.isArray(y) && x.length === y.length && x.every((v, i) => same(v, y[i]))
  if (typeof x === 'number' && typeof y === 'number') return Math.abs(x - y) < 1e-12
  return x === y
}
const enc = (v: Val): string =>
  v === null ? 'n' : Array.isArray(v) ? v.map(enc).join('_') : typeof v === 'boolean' ? (v ? '1' : '0') : typeof v === 'number' ? String(+v.toPrecision(10)) : v
const num = (s: string) => (s !== '' && Number.isFinite(+s) ? +s : undefined)

function dec(s: string, base: Val): Val | undefined {
  if (s === 'n') return null
  if (typeof base === 'boolean') return s === '1' ? true : s === '0' ? false : undefined
  if (typeof base === 'string') return /^[a-z_]+$/.test(s) ? s : undefined
  if (s.includes('_')) { // arrays only ever carry numbers
    const xs = s.split('_').map(num)
    return xs.every((x) => x !== undefined) ? (xs as number[]) : undefined
  }
  return num(s)
}

/** Fields of `a` that differ from `base`, as "key:value;key:value" (empty string when identical). */
export function encodeAssumptions(a: Rec, base: Rec): string {
  return Object.keys(base).filter((k) => k in a && !same(a[k], base[k])).map((k) => `${k}:${enc(a[k])}`).join(';')
}

/** Inverse of encodeAssumptions: unknown keys and malformed values are ignored, so a bad link can never produce a bad payload. */
export function decodeAssumptions<T extends Rec>(base: T, s: string): T {
  const out: Rec = { ...base }
  for (const part of s.split(';')) {
    const i = part.indexOf(':')
    if (i < 1) continue
    const k = part.slice(0, i)
    if (!(k in base)) continue
    const v = dec(part.slice(i + 1), base[k])
    if (v !== undefined) out[k] = v
  }
  return out as T
}

/** Query string ("" or "?s=..&a=..&w=..") for the current assumptions relative to the scenario they started from, plus the
 *  Relative tab's DCF weight when it is not the default. */
export function buildSearch(origin: Origin, a: Rec, base: Rec, weight?: number | null): string {
  const p: string[] = []
  if (origin !== 'base') p.push(`s=${origin}`)
  const d = encodeAssumptions(a, base)
  if (d) p.push(`a=${d}`)
  if (weight != null) p.push(`w=${+weight.toFixed(4)}`)
  return p.length ? `?${p.join('&')}` : ''
}

export interface UrlInit { origin: Origin; diff: string }
/** Reads ?s and ?a; null when the URL carries no assumption state. */
export function parseSearch(search: string): UrlInit | null {
  const p = new URLSearchParams(search)
  const s = p.get('s'), diff = p.get('a') ?? ''
  if (!s && !diff) return null
  return { origin: s === 'bear' || s === 'bull' ? s : 'base', diff }
}
