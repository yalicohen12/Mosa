import { Assumptions as AssumptionsSchema, RIAssumptions as RIAssumptionsSchema } from './api/gen/schemas'
import type { Assumptions, RIAssumptions } from './api/types'
import { bounds, GROWTH_PATH_LIMITS, outOfBounds, riBounds } from './bounds'
import { normFcff } from './store'
import { decodeAssumptions, encodeAssumptions, type Origin, type Rec, type UrlInit } from './urlstate'

/** A shared link is untrusted input (#97). Values are checked against the schema (zod, generated from the API) and the
 *  same bounds the sliders use; anything out of range falls back to the scenario's default and is reported, so a bad
 *  link never produces a 422 or a silently different valuation. */
export interface Checked { url: UrlInit | null; dropped: string[] }

const label = (k: string) => k.replace(/_/g, ' ')

// a link that carried state still wins over a local draft even when every value in it was dropped (URL > draft > defaults)
function finish<A extends object>(a: A, base: A, origin: Origin, dropped: string[]): Checked {
  return { url: { origin, diff: encodeAssumptions(a as unknown as Rec, base as unknown as Rec) }, dropped }
}

export function checkFcffUrl(url: UrlInit | null, defaults: Record<Origin, Assumptions>, limits: Record<string, [number, number]>): Checked {
  if (!url) return { url: null, dropped: [] }
  const base = defaults[url.origin]
  let a = decodeAssumptions(base as unknown as Rec, url.diff) as unknown as Assumptions
  const dropped: string[] = []
  const revert = (k: keyof Assumptions) => { a = { ...a, [k]: base[k] }; dropped.push(label(k)) }
  // shape and types first (zod); then ranges, the dynamic ones (terminal growth vs WACC) last
  const parsed = AssumptionsSchema.safeParse(a)
  if (!parsed.success) for (const k of new Set(parsed.error.issues.map((i) => i.path[0]))) if (typeof k === 'string' && k in base) revert(k as keyof Assumptions)
  for (const k of Object.keys(base) as (keyof Assumptions)[]) {
    const v = a[k]
    if (k === 'growth_path') {
      const [lo, hi] = limits.growth_path ?? GROWTH_PATH_LIMITS
      if (Array.isArray(v) && v.some((g) => outOfBounds(g, [lo, hi]))) revert(k)
    } else if (typeof v === 'number' && v !== base[k] && outOfBounds(v, bounds(k, limits, a))) revert(k)
  }
  // invariants the server enforces: converge years <= horizon, custom path length = horizon
  a = normFcff(a, 'horizon_years', a.horizon_years)
  return finish(a, base, url.origin, dropped)
}

export function checkRiUrl(url: UrlInit | null, defaults: Record<Origin, RIAssumptions>): Checked {
  if (!url) return { url: null, dropped: [] }
  const base = defaults[url.origin]
  let a = decodeAssumptions(base as unknown as Rec, url.diff) as unknown as RIAssumptions
  const dropped: string[] = []
  const revert = (k: keyof RIAssumptions) => { a = { ...a, [k]: base[k] }; dropped.push(label(k)) }
  const parsed = RIAssumptionsSchema.safeParse(a)
  if (!parsed.success) for (const k of new Set(parsed.error.issues.map((i) => i.path[0]))) if (typeof k === 'string' && k in base) revert(k as keyof RIAssumptions)
  for (const k of Object.keys(base) as (keyof RIAssumptions)[]) {
    const v = a[k]
    if (typeof v === 'number' && v !== base[k] && outOfBounds(v, riBounds(k, a))) revert(k)
  }
  return finish(a, base, url.origin, dropped)
}

/** ?w= is the DCF (or RI) weight in the Relative mix: a number in [0, 1]; anything else is ignored and reported. */
export function checkWeight(search: string): { w: number | null; dropped: string[] } {
  const raw = new URLSearchParams(search).get('w')
  if (raw == null) return { w: null, dropped: [] }
  const w = Number(raw)
  return raw !== '' && Number.isFinite(w) && w >= 0 && w <= 1 ? { w, dropped: [] } : { w: null, dropped: ['relative weight'] }
}

export const droppedNotice = (dropped: string[]) =>
  `This link had out-of-range values for ${dropped.join(', ')}; they were reset to the defaults.`
