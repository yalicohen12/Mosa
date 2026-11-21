import { describe, expect, it } from 'vitest'
import type { JournalEntry } from './api/types'
import { entryState, parseProbability, reviewDefault } from './journal'

const e = (over: Partial<JournalEntry>): JournalEntry => ({ id: 'x', ticker: 'T', thesis: 't', probability: 0.6, review_date: '2027-01-01',
  price_at_entry: 100, value_at_entry: null, mc_p10: null, mc_p90: null, outcome: null, resolved_at: null, price_at_review: null,
  band_hit: null, created_at: '2026-01-01T00:00:00Z', ...over })

describe('decision journal helpers (#116)', () => {
  it('reads probabilities as percent or fraction', () => {
    expect(parseProbability('70')).toBe(0.7)
    expect(parseProbability('70%')).toBe(0.7)
    expect(parseProbability('0.7')).toBe(0.7)
    expect(parseProbability('150')).toBeNull()
    expect(parseProbability('-5')).toBeNull()
    expect(parseProbability('')).toBeNull()
  })
  it('states', () => {
    expect(entryState(e({}), '2026-06-01')).toBe('open')
    expect(entryState(e({}), '2027-01-01')).toBe('due')
    expect(entryState(e({ outcome: true }), '2026-06-01')).toBe('held')
    expect(entryState(e({ outcome: false }), '2026-06-01')).toBe('failed')
  })
  it('defaults the review date to a year out', () => {
    expect(reviewDefault(new Date('2026-01-01T00:00:00Z'))).toBe('2027-01-01')
  })
})
