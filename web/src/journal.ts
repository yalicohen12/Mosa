import type { JournalEntry } from './api/types'

/** Decision-journal helpers (#116). Pure, so they are tested without rendering. */

export const JOURNAL_KEY = ['journal'] as const

/** Parse the probability field: "70", "70%" or "0.7" all mean 70%. */
export function parseProbability(s: string): number | null {
  const t = s.trim().replace('%', '')
  if (t === '') return null
  const x = Number(t)
  if (!Number.isFinite(x) || x < 0) return null
  const p = x > 1 ? x / 100 : x
  return p <= 1 ? p : null
}

/** ISO date `days` after `from` (default review horizon: one year). */
export const reviewDefault = (from: Date, days = 365): string => new Date(from.getTime() + days * 864e5).toISOString().slice(0, 10)

export type EntryState = 'open' | 'due' | 'held' | 'failed'
export function entryState(e: JournalEntry, today: string): EntryState {
  if (e.outcome === true) return 'held'
  if (e.outcome === false) return 'failed'
  return e.review_date <= today ? 'due' : 'open'
}
export const STATE_LABEL: Record<EntryState, string> = { open: 'Open', due: 'Due for review', held: 'Held', failed: 'Did not hold' }
