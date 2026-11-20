import type { RIHistoryRow, RIRow } from './api/types'

/** Chart-ready series from the company history; TTM is dropped, nulls stay null so lines break instead of plunging to 0. */
export function historySeries(h: RIHistoryRow[]) {
  const fy = h.filter((r) => r.label !== 'TTM')
  return {
    labels: fy.map((r) => r.label),
    bv: fy.map((r) => r.book_value_ps),
    tbv: fy.map((r) => r.tangible_bv_ps),
    roe: fy.map((r) => r.roe),
    rotce: fy.map((r) => r.rotce),
    payout: fy.map((r) => r.payout),
  }
}

export const sumPv = (rows: RIRow[]) => rows.reduce((s, r) => s + r.pv, 0)

/** Gap between the market-implied sustainable ROE and yours, in percentage points (null if unsolved). */
export const roeGapPt = (implied: number | null | undefined, current: number) => (implied == null ? null : (implied - current) * 100)
