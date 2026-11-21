import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { MosGauge } from './components/MosGauge'
import { fairZone, gapText, gaugeScale, HYSTERESIS, REVEAL_KEY, stickyBand } from './gauge'
import type { SummaryVM } from './summary'

beforeAll(() => {
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
beforeEach(() => sessionStorage.clear())
afterEach(cleanup)

const vm = (value: number, price: number, ticker = 'TEST'): SummaryVM => ({
  ticker, name: 'Test Co', sector: '', industry: '', asOf: '2026-11-20', price, model: 'fcff', value, valueName: 'Base value',
  bear: value * 0.7, bull: value * 1.3, sentence: null, drivers: [],
  verdict: { kind: 'fair', mos: 1 - price / value, upside: value / price - 1, low: false, reasons: [] },
} as SummaryVM)

describe('gauge geometry (#68)', () => {
  it('fair zone is the price range where MoS is between the thresholds', () => {
    expect(fairZone(100)).toEqual([80, 120])
  })
  it('scale covers every point with padding and maps to 0..100', () => {
    const s = gaugeScale([50, 100, 150])
    expect(s.x(50)).toBeGreaterThan(0)
    expect(s.x(150)).toBeLessThan(100)
    expect(s.x(100)).toBeCloseTo(50)
  })
  it('describes the gap in words', () => {
    expect(gapText(100, 148)).toBe('price 48% above value')
    expect(gapText(100, 70)).toBe('price 30% below value')
    expect(gapText(100, 100.2)).toBe('price about equal to value')
  })
})

describe('threshold hysteresis (#68)', () => {
  it('does not chatter when MoS hovers on a threshold', () => {
    let band = stickyBand(0.19, null)
    expect(band).toBe('fair')
    for (const m of [0.2001, 0.1999, 0.2002, 0.1998]) band = stickyBand(m, band)
    expect(band).toBe('fair')
  })
  it('switches once MoS is clearly past the threshold, both ways', () => {
    expect(stickyBand(0.2 + HYSTERESIS + 0.001, 'fair')).toBe('under')
    expect(stickyBand(0.2 - HYSTERESIS - 0.001, 'under')).toBe('fair')
    expect(stickyBand(-0.2 - HYSTERESIS - 0.001, 'fair')).toBe('over')
  })
})

describe('MosGauge (#68)', () => {
  it('states the verdict and every number in text, not colour alone', () => {
    render(<MosGauge vm={vm(178, 343)} />)
    expect(screen.getByText('Overvalued: price 93% above value')).toBeTruthy()
    const fig = screen.getByRole('figure')
    expect(fig.getAttribute('aria-label')).toContain('Fair between $142 and $214')
    expect(screen.getByTestId('gap-fill').dataset.band).toBe('over')
    expect(screen.getByText(/Fair zone/)).toBeTruthy()
  })
  it('plays the reveal once per ticker per session', async () => {
    render(<MosGauge vm={vm(100, 80, 'AAA')} />)
    await act(async () => { await new Promise((r) => requestAnimationFrame(() => r(null))) })
    expect(sessionStorage.getItem(REVEAL_KEY('AAA'))).toBe('1')
  })
})
