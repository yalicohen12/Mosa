import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeAll, describe, expect, it } from 'vitest'
import type { CompanyReady } from './api/types'
import { AssumptionsLayout } from './components/AssumptionsLayout'
import { ANCHOR, BAR_VAR, StickyVerdictBar, SummaryTab, VerdictHero } from './components/Summary'
import fixture from './fixtures/company.json'
import { buildVM, DEFAULT_TAB, fcffDrivers, resolveTab } from './summary'

const co = fixture as unknown as CompanyReady // price 270.4 vs base 147.2: overvalued
const mk = (over: Partial<CompanyReady> = {}) => {
  const c = { ...co, ...over }
  return buildVM(c, 'base', { value: c.scenario_values.base, reverse: { noun: 'year-one revenue growth', implied: 0.22, current: 0.07 } }, fcffDrivers(c.default_assumptions.base, 0.096, c.default_provenance))
}
const wrap = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>)

afterEach(cleanup)
beforeAll(() => { globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } })

describe('tab routing', () => {
  it('Summary is the default and old deep links still resolve', () => {
    expect(DEFAULT_TAB).toBe('summary')
    expect(resolveTab(undefined)).toEqual({ active: 'summary', redirect: true }) // /c/AAPL
    expect(resolveTab('nonsense')).toEqual({ active: 'summary', redirect: true })
    for (const t of ['summary', 'overview', 'dcf', 'mc', 'rel']) expect(resolveTab(t)).toEqual({ active: t, redirect: false })
  })
})

describe('verdict hero', () => {
  it('shows verdict as text, the sentence, the range and the thresholds note', () => {
    wrap(<VerdictHero vm={mk()} notes={[]} />)
    expect(screen.getByText('Overvalued')).toBeTruthy()
    expect(screen.getByText(/the price is 84% above Mosa's value of \$147\.21; the market is pricing in about 22% year-one revenue growth vs Mosa's 7%/)).toBeTruthy()
    expect(screen.getByRole('figure').getAttribute('aria-label')).toMatch(/price \$270\.40; bear to bull \$100 to \$207/)
    expect(screen.getByText(/Default thresholds/)).toBeTruthy()
  })
  it('low reliability keeps the verdict and adds a caveat', () => {
    wrap(<VerdictHero vm={mk({ reliability: { level: 'low', reasons: ['thin history'] } })} notes={[]} />)
    expect(screen.getByText('Overvalued')).toBeTruthy()
    expect(screen.getByText('Low confidence.')).toBeTruthy()
    expect(screen.getByText('thin history')).toBeTruthy()
  })
  it('unusable shows no verdict label, number or range, only the reasons', () => {
    const { container } = wrap(<VerdictHero vm={mk({ reliability: { level: 'unusable', reasons: ['Negative equity'] } })} notes={[]} />)
    expect(screen.getByText('Not meaningful for this company')).toBeTruthy()
    expect(screen.getByText('Negative equity')).toBeTruthy()
    expect(screen.queryByText('Overvalued')).toBeNull()
    expect(screen.queryByRole('figure')).toBeNull()
    expect(container.textContent).not.toContain('147.21')
  })
  it('unusable summary tab hides drivers and odds', () => {
    wrap(<SummaryTab vm={mk({ reliability: { level: 'unusable', reasons: ['x'] } })} chart={<div>chart</div>} notes={[]} model="fcff" live={null} />)
    expect(screen.queryByText('chart')).toBeNull()
    expect(screen.queryByText('What drives this')).toBeNull()
  })
})

describe('summary tab', () => {
  it('lists three drivers linking to the field that edits them, and offers Monte Carlo when none is cached', () => {
    wrap(<SummaryTab vm={mk()} chart={<div>chart</div>} notes={[]} model="fcff" live={null} />)
    const links = screen.getAllByRole('link', { name: /^Edit / })
    expect(links).toHaveLength(3)
    expect(links[0].getAttribute('href')).toBe('/c/AAPL/dcf#revenue_growth_y1-n')
    expect(screen.getByRole('link', { name: 'Run Monte Carlo' }).getAttribute('href')).toBe('/c/AAPL/mc')
  })
})

describe('mobile assumptions sheet', () => {
  it('stays closed on desktop layout; on a phone a button opens a sheet with the live value and the panel', () => {
    window.matchMedia = ((q: string) => ({ matches: true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
    wrap(<AssumptionsLayout vm={mk()} panel={<div>the panel</div>}><div>results</div></AssumptionsLayout>)
    expect(screen.getByText('results')).toBeTruthy()
    expect(screen.queryByText('the panel')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Assumptions' }))
    const dlg = screen.getByRole('dialog')
    expect(dlg.textContent).toContain('the panel')
    expect(dlg.textContent).toContain('$147.21') // live value visible while editing
    fireEvent.click(screen.getByRole('button', { name: 'Close assumptions' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })
  it('on a phone docks a result bar with the value and verdict, replacing the top sticky bar (#58)', () => {
    window.matchMedia = ((q: string) => ({ matches: true, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
    const { unmount } = wrap(<AssumptionsLayout vm={mk()} panel={<div>the panel</div>} title="Distributions"><div>results</div></AssumptionsLayout>)
    const bar = screen.getByRole('region', { name: 'Result' })
    expect(bar.textContent).toContain('$147.21')
    expect(bar.textContent).toMatch(/Overvalued|Fair|Undervalued/)
    expect(document.documentElement.hasAttribute('data-result-bar')).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Distributions' }))
    expect(screen.getByRole('button', { name: 'Close distributions' })).toBeTruthy()
    unmount()
    expect(document.documentElement.hasAttribute('data-result-bar')).toBe(false)
  })
})

describe('sticky verdict bar offset', () => {
  it('publishes its height while shown so sticky panels sit below it, and clears it on unmount', () => {
    let fire: (top: number) => void = () => {}
    const prevIO = globalThis.IntersectionObserver
    globalThis.IntersectionObserver = class {
      constructor(cb: (e: { isIntersecting: boolean; boundingClientRect: { top: number } }[]) => void) {
        fire = (top) => cb([{ isIntersecting: false, boundingClientRect: { top } }])
      }
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof IntersectionObserver
    const h = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetHeight')
    Object.defineProperty(HTMLElement.prototype, 'offsetHeight', { configurable: true, get: () => 44 })
    const anchor = document.createElement('div')
    anchor.id = ANCHOR
    document.body.appendChild(anchor)
    try {
      const r = wrap(<StickyVerdictBar vm={mk()} />)
      const v = () => document.documentElement.style.getPropertyValue(BAR_VAR)
      expect(v()).toBe('0px')
      act(() => fire(-100))
      expect(v()).toBe('44px')
      r.unmount()
      expect(v()).toBe('')
    } finally {
      anchor.remove()
      if (h) Object.defineProperty(HTMLElement.prototype, 'offsetHeight', h)
      globalThis.IntersectionObserver = prevIO
    }
  })
})
