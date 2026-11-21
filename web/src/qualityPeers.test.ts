import { describe, expect, it } from 'vitest'
import { peerSentence } from './quality'

describe('quality score peer sentence (#105)', () => {
  it('states score, rank, sample, group and median in words', () => {
    const r = { score: 3.2, percentile: 0.53, n: 130, median: 2.68, group: 'US filers in SIC 35xx', widened: true }
    expect(peerSentence("Altman Z''", r, 2)).toBe("Altman Z'' 3.20 is higher than 53% of 130 US filers in SIC 35xx (median 2.68).")
    expect(peerSentence('Piotroski F', { ...r, score: 9, percentile: 1, median: 5 }, 0)).toBe('Piotroski F 9 is higher than 99% of 130 US filers in SIC 35xx (median 5).')
    expect(peerSentence("Altman Z''", { ...r, score: -4.72, percentile: 0.05, median: 1.73 }, 2)).toMatch(/^Altman Z'' −4.72 is higher than 5% of/)
  })
})
