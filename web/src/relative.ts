import type { BarKind, FieldBar, MultipleKey, PeerRow, Range3, RelativeReady } from './api/types'

export const MULT: [MultipleKey, string][] = [
  ['pe', 'P/E'], ['pb', 'P/B'], ['ptbv', 'P/TBV'], ['ps', 'P/S'], ['ev_sales', 'EV/Sales'], ['ev_ebitda', 'EV/EBITDA'], ['ev_ebit', 'EV/EBIT'], ['ev_fcf', 'EV/FCF'],
]
export const CORE: MultipleKey[] = ['pe', 'ev_ebitda', 'ev_ebit', 'ev_fcf']
export const FIN_MULT: MultipleKey[] = ['pe', 'pb', 'ptbv']
/** Multiples shown for a model; P/TBV only for financials (RI), where EV and sales multiples are meaningless. */
export const multsFor = (ri: boolean): [MultipleKey, string][] => MULT.filter(([k]) => (ri ? FIN_MULT.includes(k) : k !== 'ptbv'))
export const CHART_MULT: MultipleKey[] = ['pe', 'ev_ebitda', 'ps', 'pb', 'ev_fcf']

/** Per-model wording: financials are valued by residual income (RI), everyone else by DCF. */
export const valueName = (ri: boolean) => (ri ? 'Residual income' : 'DCF')
export const weightName = (ri: boolean) => (ri ? 'RI' : 'DCF')

export interface FieldRow { label: string; kind: BarKind; bar: FieldBar | null } // bar null = n/m

/** Short chart-axis name: the model name for the value bar, so it is never truncated; other rows keep their label. */
export const axisName = (r: FieldRow, ri: boolean) => (r.kind === 'dcf' ? valueName(ri) : r.label)

/** Football-field rows in display order. Multiples with no usable range (absent from the API bars) become n/m rows. */
export function fieldRows(bars: FieldBar[], mults: [MultipleKey, string][] = multsFor(false), ri = false): FieldRow[] {
  const by = new Map(bars.map((b) => [b.label, b]))
  const rows: FieldRow[] = []
  const one = (kind: BarKind) => bars.filter((b) => b.kind === kind).map((b) => ({ label: b.label, kind, bar: b }))
  rows.push(...one('dcf').map((r) => ({ ...r, label: `${valueName(ri)} (bear–bull)` }))) // the API label says DCF even for financials
  for (const [kind, suffix] of [['peer', 'peers'], ['history', 'own history']] as const)
    for (const [, l] of mults) {
      const label = `${l} (${suffix})`
      rows.push({ label, kind, bar: by.get(label) ?? null })
    }
  rows.push(...one('range52w'), ...one('blend'))
  return rows
}

type Blended = NonNullable<RelativeReady['blended']>

/** The DCF/RI + multiples mix, computed exactly as the API does (app/engine/relative.py `blend`): a missing side gets
 *  weight 0 and the other 1. Both legs are in every response, so moving the weight never needs a request (#72). */
export function blendOf(r: { dcf: Range3 | null; relative_value: RelativeReady['relative_value'] }, w: number): Blended | null {
  const dcf = r.dcf, rel = r.relative_value
  if (!dcf && !rel) return null
  const used = !rel ? 1 : !dcf ? 0 : w
  const at = (n: 'low' | 'mid' | 'high') => (dcf ? dcf[n] : 0) * used + (rel ? rel[n] : 0) * (1 - used)
  return { low: at('low'), mid: at('mid'), high: at('high'), dcf_weight: used, relative: rel }
}

/** A response re-blended at weight `w`: the blend card and the football field's blend bar both follow the slider. */
export function withBlend(r: RelativeReady, w: number): RelativeReady {
  const blended = blendOf(r, w) ?? r.blended  // a ready response always has a DCF side, so this never falls back in practice
  const rest = r.football_field.bars.filter((b) => b.kind !== 'blend')
  const bars = blended ? [...rest, { label: 'Mix with multiples', kind: 'blend' as const, low: blended.low, mid: blended.mid, high: blended.high }] : rest
  return { ...r, blended, football_field: { ...r.football_field, bars } }
}

/** Football-field x-axis start: 0 while every range is positive; below zero (to the lowest low) when a value range goes
 *  negative, e.g. a DCF bear case under a loss-maker's placeholder margin, so the bar is drawn instead of clipped. */
export const fieldAxisMin = (rows: FieldRow[]): 0 | 'dataMin' => (rows.some((q) => q.bar && q.bar.low < 0) ? 'dataMin' : 0)

/** "top 3% of its own history" style text from a 0..1 percentile. */
export const pctileText = (p: number | null | undefined) =>
  p == null ? '–' : p >= 0.995 ? 'at its 10y high' : p <= 0.005 ? 'at its 10y low' : `${Math.round(p * 100)}th pct`

export interface MultBar { ticker: string; v: number; target: boolean }
/** Target + peers for one multiple, highest first; n/m (null, non-finite or non-positive) values are left out. */
export function multBars(ticker: string, target: number | null | undefined, peers: PeerRow[], k: MultipleKey): MultBar[] {
  const ok = (v: number | null | undefined): v is number => v != null && Number.isFinite(v) && v > 0
  const bars = peers.filter((p) => ok(p.multiples[k])).map((p) => ({ ticker: p.ticker, v: p.multiples[k] as number, target: false }))
  if (ok(target)) bars.push({ ticker, v: target, target: true })
  return bars.sort((a, b) => b.v - a.v)
}
/** Inline-chart height for a bar list: compact rows in the overview grid, roomy rows when large. */
export const multHeight = (n: number, large: boolean) => Math.max(large ? 220 : 110, n * (large ? 28 : 17) + (large ? 44 : 34)) // 17 px rows fit 12 px ticker labels

/** Tickers the peer editor starts from: the resolved rows, plus, for a saved custom set, the tickers the server
 *  skipped (no data yet), so applying an edit keeps them unless the user removes them. */
export const peerDraftSeed = (p: RelativeReady['peers']): string[] =>
  p.source === 'custom' ? [...new Set([...p.rows.map((r) => r.ticker), ...p.skipped.map((s) => s.ticker)])] : p.rows.map((r) => r.ticker)
