import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { Assumptions, BaseRate } from './api/types'
import { forecastCagr, growthByYear, percentileRank, rankPhrase } from './baserates'
import { BaseRateStrip } from './components/BaseRateStrip'
import fixture from './fixtures/baserates.json'

afterEach(cleanup)

const linear = Array.from({ length: 99 }, (_, i) => (i + 1) / 100) // p(k) = k/100

describe('percentileRank', () => {
  it('interpolates between quantiles and clamps beyond p1/p99', () => {
    expect(percentileRank(0.5, linear)).toBeCloseTo(50)
    expect(percentileRank(0.255, linear)).toBeCloseTo(25.5)
    expect(percentileRank(-1, linear)).toBe(0)
    expect(percentileRank(2, linear)).toBe(100)
  })
  it('puts a value on a flat run at the middle of the run, not above it', () => {
    const q = [...Array(40).fill(0), ...Array.from({ length: 59 }, (_, i) => (i + 1) / 100)] // 40% of values are exactly 0
    expect(percentileRank(0, q)).toBeCloseTo(20.5)
  })
  it('phrases the ends as bounds', () => {
    expect(rankPhrase(0)).toBe('lower than 99% of')
    expect(rankPhrase(100)).toBe('higher than 99% of')
    expect(rankPhrase(81.6)).toBe('higher than 82% of')
  })
})

describe('forecast growth', () => {
  const a = { revenue_growth_y1: 0.2, revenue_growth_end: 0.04, terminal_growth: 0.03, horizon_years: 5, growth_path: null } as unknown as Assumptions
  it('fades linearly like the engine and compounds the first five years', () => {
    expect(growthByYear(a)).toEqual([0.2, 0.16, 0.12, 0.08, 0.04].map((x) => expect.closeTo(x, 10)))
    expect(forecastCagr(a)).toBeCloseTo((1.2 * 1.16 * 1.12 * 1.08 * 1.04) ** (1 / 5) - 1, 10)
  })
  it('uses the custom path when set', () => {
    expect(forecastCagr({ ...a, growth_path: [0.1, 0.1, 0.1, 0.1, 0.1, 0.5] })).toBeCloseTo(0.1, 10)
  })
})

describe('BaseRateStrip', () => {
  const rate = fixture.metrics.rev_cagr_1y as BaseRate
  it('states the rank, sample and peer group in text', () => {
    render(<BaseRateStrip rate={{ ...rate, group: { ...rate.group, widened: false } }} value={0.3} what="one-year revenue growth" />)
    const t = screen.getByTestId('base-rate').textContent ?? ''
    expect(t).toMatch(/30\.0% is higher than \d+% of 346 company-years \(US filers with over \$100B revenue, \d{4}–\d{4}\)\./)
    expect(t).not.toContain('no closer peer group')
    expect(t).toMatch(/Median 5\.0%/)
  })
  it('says when the sample is too small instead of showing percentiles', () => {
    render(<BaseRateStrip rate={{ ...rate, n: 12, percentiles: null, quantiles: null }} value={0.1} what="EBIT margin" />)
    expect(screen.getByTestId('base-rate').textContent).toBe('Base rate for EBIT margin: insufficient sample (12 company-years, needs 30).')
  })
  it('says when the peer group was widened', () => {
    render(<BaseRateStrip rate={{ ...rate, group: { ...rate.group, widened: true } }} value={0.05} what="x" />)
    expect(screen.getByTestId('base-rate').textContent).toContain('no closer peer group had enough data')
  })
})
