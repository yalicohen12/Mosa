import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { Provenance } from './components/SliderField'
import { Term } from './components/Term'
import { waccBreakdown } from './explain'
import { GLOSSARY, glossaryAnchor, TERM_IDS } from './glossary'
import GlossaryPage from './pages/GlossaryPage'

afterEach(cleanup)

describe('glossary (#56)', () => {
  it('has at least 25 entries, each with a definition and a why-it-matters line', () => {
    expect(TERM_IDS.length).toBeGreaterThanOrEqual(25)
    for (const id of TERM_IDS) {
      expect(GLOSSARY[id].short.length, id).toBeGreaterThan(20)
      expect(GLOSSARY[id].why.length, id).toBeGreaterThan(20)
    }
  })

  it('the glossary page has an anchor for every term', () => {
    render(<MemoryRouter><GlossaryPage /></MemoryRouter>)
    for (const id of TERM_IDS) expect(document.getElementById(glossaryAnchor(id)), id).not.toBeNull()
  })

  it('a Term opens its definition with formula, why and a glossary link, and closes on Escape', async () => {
    render(<MemoryRouter><Term id="wacc" live="cost of equity 9%">WACC</Term></MemoryRouter>)
    fireEvent.click(screen.getByRole('button', { name: 'WACC: definition' }))
    const dlg = await screen.findByRole('dialog')
    expect(dlg.textContent).toContain('WACC = E/V × cost of equity')
    expect(dlg.textContent).toContain('Why it matters')
    expect(dlg.textContent).toContain('Here: cost of equity 9%')
    expect(screen.getByRole('link', { name: 'Glossary' }).getAttribute('href')).toBe('/glossary#g-wacc')
    fireEvent.keyDown(dlg, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('a field info popover shows the meaning and where the default came from', async () => {
    render(<MemoryRouter><Provenance text="Damodaran industry median" term="beta" label="Beta" /></MemoryRouter>)
    fireEvent.click(screen.getByRole('button', { name: 'About Beta' }))
    const dlg = await screen.findByRole('dialog')
    expect(dlg.textContent).toContain('moved with the market')
    expect(dlg.textContent).toContain('Default from: Damodaran industry median')
  })

  it('the live WACC breakdown reproduces the engine formula', () => {
    const a = { risk_free: 0.04, beta: 1.2, equity_risk_premium: 0.05, specific_premium: 0, cost_of_debt_pretax: 0.05, debt_weight: 0.2, tax_rate: 0.25 }
    const ke = 0.04 + 1.2 * 0.05 // 10%
    const wacc = 0.8 * ke + 0.2 * 0.05 * 0.75 // 8.75%
    const s = waccBreakdown(a, wacc)
    expect(s).toContain('= 10.00%')
    expect(s).toContain('= 8.75%')
    expect(s).toContain('after-tax cost of debt 3.75%')
  })
})
