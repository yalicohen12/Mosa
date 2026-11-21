import type { HistoryRow, ReverseSolve } from './api/types'
import { fmtPct, fmtUsd } from './format'

/**
 * The market-implied story in words (#12): what the price implies, set against what the company has actually done.
 * The implied numbers come from the server's reverse DCF; this only compares them with the reported history
 * (no valuation maths here). The two largest gaps are kept, measured as a share of each assumption's slider range.
 */
export interface StoryLine { key: string; text: string; gap: number }

type Reverse = Partial<Record<string, ReverseSolve>> | null | undefined
const SPAN = { revenue_growth_y1: 0.9, ebit_margin_target: 1.8, wacc: 0.22 } as const

const solved = (s: ReverseSolve | undefined): number | null => (s?.solved && s.implied != null && Number.isFinite(s.implied) ? s.implied : null)
const fiscal = (h: HistoryRow[]) => h.filter((r) => /^FY/.test(r.label))

/** Compound annual revenue growth over the last `years` fiscal years (fewer when history is short); null if it can't be measured. */
export function revenueCagr(h: HistoryRow[], years = 3): { rate: number; years: number } | null {
  const fy = fiscal(h).filter((r) => r.revenue != null && r.revenue > 0)
  const n = Math.min(years, fy.length - 1)
  if (n < 1) return null
  const end = fy[fy.length - 1].revenue as number, start = fy[fy.length - 1 - n].revenue as number
  return { rate: (end / start) ** (1 / n) - 1, years: n }
}

/** Average operating margin over the last `years` fiscal years, with the range seen. */
export function marginHistory(h: HistoryRow[], years = 5): { avg: number; low: number; high: number; years: number } | null {
  const m = fiscal(h).map((r) => r.ebit_margin).filter((x): x is number => x != null && Number.isFinite(x)).slice(-years)
  if (!m.length) return null
  return { avg: m.reduce((a, b) => a + b, 0) / m.length, low: Math.min(...m), high: Math.max(...m), years: m.length }
}

const yrs = (n: number) => (n === 1 ? 'year' : `${n} years`)

export function impliedStory(price: number | null | undefined, reverse: Reverse, history: HistoryRow[], computedWacc?: number | null): StoryLine[] {
  if (price == null || !reverse) return []
  const p = fmtUsd(price)
  const out: StoryLine[] = []
  const g = solved(reverse.revenue_growth_y1), cagr = revenueCagr(history)
  if (g != null && cagr) {
    out.push({ key: 'growth', gap: Math.abs(g - cagr.rate) / SPAN.revenue_growth_y1,
      text: `The ${p} price implies revenue growth of ${fmtPct(g)} next year; over the last ${yrs(cagr.years)} revenue grew ${fmtPct(cagr.rate)} a year.` })
  }
  const m = solved(reverse.ebit_margin_target), mh = marginHistory(history)
  if (m != null && mh) {
    const range = mh.years > 1 ? ` (between ${fmtPct(mh.low)} and ${fmtPct(mh.high)})` : ''
    out.push({ key: 'margin', gap: Math.abs(m - mh.avg) / SPAN.ebit_margin_target,
      text: `The ${p} price implies a long-run operating margin of ${fmtPct(m)}; the last ${yrs(mh.years)} averaged ${fmtPct(mh.avg)}${range}.` })
  }
  const w = solved(reverse.wacc)
  if (w != null && computedWacc != null && Number.isFinite(computedWacc)) {
    out.push({ key: 'wacc', gap: Math.abs(w - computedWacc) / SPAN.wacc,
      text: `The ${p} price implies investors accept a ${fmtPct(w)} return, against the ${fmtPct(computedWacc)} cost of capital computed from the company's beta and rates.` })
  }
  return out.sort((a, b) => b.gap - a.gap).slice(0, 2)
}
