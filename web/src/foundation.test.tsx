import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation, useNavigationType, useParams } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { CompanyReady } from './api/types'
import { Tabs } from './components/Tabs'
import { badgeLevel, badgeText, dqLabel, noteCount, toNotes } from './dataQuality'
import fixture from './fixtures/company.json'
import { fmtBig, fmtUsd, upsideClass } from './format'
import { pickTicker } from './search'
import { useAssumptions, useRI } from './store'
import { buildSearch, decodeAssumptions, encodeAssumptions, parseSearch, type Rec } from './urlstate'

const co = fixture as unknown as CompanyReady
const base = co.default_assumptions.base as unknown as Rec

describe('url state', () => {
  it('round-trips a diff, including null, boolean, enum and array fields', () => {
    const a = { ...base, wacc_override: 0.0875, tax_rate: 0.19, mid_year: !base.mid_year, sbc_treatment: 'addback', revenue_growth_end: null, growth_path: [0.1, 0.09, -0.02, 0.05, 0.04] }
    const s = encodeAssumptions(a, base)
    expect(s).not.toContain('horizon_years') // unchanged fields stay out
    expect(decodeAssumptions(base, s)).toEqual(a)
  })
  it('is empty when nothing changed and ignores junk', () => {
    expect(encodeAssumptions(base, base)).toBe('')
    expect(decodeAssumptions(base, 'nope:1;tax_rate:abc;beta:;;x')).toEqual(base)
  })
  it('builds and parses the query string', () => {
    expect(buildSearch('base', base, base)).toBe('')
    const q = buildSearch('bull', { ...base, tax_rate: 0.2 }, base)
    expect(q).toBe('?s=bull&a=tax_rate:0.2')
    expect(parseSearch(q)).toEqual({ origin: 'bull', diff: 'tax_rate:0.2' })
    expect(parseSearch('')).toBeNull()
  })
})

describe('assumption stores persist per ticker', () => {
  beforeEach(() => { localStorage.clear(); useAssumptions.setState({ ticker: null, defaults: null }); useRI.setState({ ticker: null, defaults: null }) })
  it('FCFF edits survive a refetch (new defaults object) and a ticker revisit', () => {
    const s = () => useAssumptions.getState()
    s().init('AAPL', co.default_assumptions)
    s().set('tax_rate', 0.31)
    s().init('MSFT', co.default_assumptions)
    expect(s().assumptions!.tax_rate).toBe(co.default_assumptions.base.tax_rate)
    s().init('AAPL', structuredClone(co.default_assumptions)) // revisit with a fresh server response
    expect(s().assumptions!.tax_rate).toBe(0.31)
    expect(s().scenario).toBe('custom')
  })
  it('a shared link beats saved state', () => {
    const s = () => useAssumptions.getState()
    s().init('AAPL', co.default_assumptions)
    s().set('tax_rate', 0.31)
    s().init('AAPL', structuredClone(co.default_assumptions), { origin: 'bull', diff: 'tax_rate:0.2' })
    expect(s().assumptions!.tax_rate).toBe(0.2)
    expect(s().origin).toBe('bull')
  })
  it('a scenario click keeps edits for Undo', () => {
    const s = () => useAssumptions.getState()
    s().init('AAPL', co.default_assumptions)
    s().applyScenario('bear')
    expect(s().prev).toBeNull() // nothing to lose
    s().set('tax_rate', 0.31)
    s().applyScenario('bull')
    expect(s().assumptions!.tax_rate).toBe(co.default_assumptions.bull.tax_rate)
    expect(s().prev).not.toBeNull()
    s().undo()
    expect(s().assumptions!.tax_rate).toBe(0.31)
    expect(s().scenario).toBe('custom')
    expect(s().origin).toBe('bear')
    expect(s().prev).toBeNull()
  })
})

describe('helpers', () => {
  it('formats negative dollars with a true minus and no negative zero', () => {
    expect(fmtUsd(-5)).toBe('−$5.00')
    expect(fmtUsd(-0.001)).toBe('$0.00')
    expect(fmtBig(-1200)).toBe('−$1.2B')
  })
  it('colours valuation blue/orange and leaves the fair band neutral', () => {
    expect([upsideClass(0.3), upsideClass(0), upsideClass(-0.3)]).toEqual(['text-undervalued', '', 'text-overvalued'])
  })
  it('Enter uses what was typed unless the hits answer it', () => {
    const hits = [{ ticker: 'AAPL', name: 'Apple' }]
    expect(pickTicker('msft', hits, false)).toBe('MSFT') // stale hits
    expect(pickTicker('app', hits, true)).toBe('AAPL')
    expect(pickTicker('aapl', [{ ticker: 'AAPLX', name: 'x' }, ...hits], true)).toBe('AAPL')
    expect(pickTicker('  ', hits, true)).toBe('')
  })
  it('labels data notes for humans and orders by severity', () => {
    expect(dqLabel('nwc')).toBe('Working capital')
    expect(dqLabel('quarter_gap:2024-03-31')).toBe('Quarterly data gap')
    expect(dqLabel('some_new_flag')).toBe('Some new flag')
    const n = toNotes([{ field: 'leases', severity: 'info', msg: 'a' }, { field: 'nwc', severity: 'critical', msg: 'b' }], ['w'])
    expect(n.map((x) => x.severity)).toEqual(['critical', 'warn', 'info'])
    expect(badgeLevel(n)).toBe('critical')
    expect(badgeLevel([], { level: 'low', reasons: [] })).toBe('warn')
    expect(badgeLevel([])).toBe('ok')
  })
  it('header badge and notes summary agree: info-only is "N notes" (neutral), warnings say so', () => {
    const info = toNotes([{ field: 'leases', severity: 'info', msg: 'a' }, { field: 'da', severity: 'info', msg: 'b' }])
    expect(badgeLevel(info)).toBe('info')
    expect(badgeText(info)).toBe('2 notes')
    expect(noteCount(info.length)).toBe('2 notes') // same words in the panel summary, no "(no problems found)"
    expect(badgeText(toNotes([{ field: 'nwc', severity: 'warn', msg: 'a' }, { field: 'da', severity: 'info', msg: 'b' }]))).toBe('1 warning')
    expect(badgeText([], { level: 'low', reasons: [] })).toBe('Low confidence')
    expect(badgeText([])).toBe('Data OK')
  })
})

describe('routed tabs', () => {
  const tabs = [{ id: 'overview', label: 'Overview' }, { id: 'dcf', label: 'DCF' }, { id: 'mc', label: 'Monte Carlo' }]
  const Nav = () => { const t = useNavigationType(); const { pathname } = useLocation(); return <output data-testid="nav">{`${t} ${pathname}`}</output> }
  const Page = () => { const { tab = 'dcf' } = useParams(); return <><Tabs base="/c/AAPL" tabs={tabs} active={tab} /><Nav /></> }
  const App = () => (
    <MemoryRouter initialEntries={['/c/AAPL/dcf?s=bull']}>
      <Routes><Route path="/c/:ticker/:tab" element={<Page />} /></Routes>
    </MemoryRouter>
  )
  afterEach(cleanup)
  it('has the ARIA roles, marks the routed tab selected and keeps the query string in tab links', () => {
    render(<App />)
    expect(screen.getByRole('tablist', { name: 'Valuation views' })).toBeTruthy()
    const t = screen.getAllByRole('tab')
    expect(t.map((x) => x.getAttribute('aria-selected'))).toEqual(['false', 'true', 'false'])
    expect(t[1].getAttribute('aria-controls')).toBe(screen.getByRole('tabpanel').id)
    expect(t[2].getAttribute('href')).toBe('/c/AAPL/mc?s=bull')
  })
  it('arrow keys move focus only (wrapping); Enter activates and replaces the history entry', async () => {
    render(<App />)
    const tab = () => screen.getAllByRole('tab')
    const sel = () => tab().findIndex((x) => x.getAttribute('aria-selected') === 'true')
    const focused = () => tab().findIndex((x) => x === document.activeElement)
    const press = async (key: string, to: number) => {
      fireEvent.keyDown(tab()[focused()], { key })
      await waitFor(() => expect(focused()).toBe(to)) // Radix roving focus moves on the next tick
      expect(sel()).toBe(1) // manual activation: arrowing past Monte Carlo must not open it
    }
    tab()[1].focus()
    await press('ArrowRight', 2)
    await press('ArrowRight', 0)
    await press('ArrowLeft', 2)
    await press('Home', 0)
    await press('End', 2)
    expect(screen.getByTestId('nav').textContent).toBe('POP /c/AAPL/dcf')
    fireEvent.keyDown(tab()[2], { key: 'Enter' })
    await waitFor(() => expect(sel()).toBe(2))
    expect(screen.getByTestId('nav').textContent).toBe('REPLACE /c/AAPL/mc')
  })
})
