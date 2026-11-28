import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { EX } from './methodology/example'
import MethodologyPage from './pages/MethodologyPage'

afterEach(cleanup)

const sum = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0)
/** Present value of the example's cash flows plus its terminal value, per share, at terminal growth g. */
const perShare = (g: number) => {
  const r = EX.wacc
  const n = EX.fcff.length
  const flows = sum(EX.fcff.map((f, i) => f / (1 + r) ** (i + 1)))
  const tv = (EX.fcff[n - 1] * (1 + g)) / (r - g) / (1 + r) ** n
  return (flows + tv - EX.debt - EX.leases + EX.cash + EX.stakes) / EX.shares
}

describe('methodology worked example', () => {
  it('the first year builds up to its free cash flow', () => {
    const y = EX.year1
    expect(y.ebit).toBe(y.revenue * y.margin)
    expect(y.ebit * (1 - EX.tax) + y.da - y.capex - y.nwc).toBe(EX.fcff[0])
  })

  it('the discount rate follows the two formulas', () => {
    const w = EX.capital
    const equity = w.riskFree + w.beta * w.erp
    expect(equity).toBeCloseTo(w.costOfEquity, 10)
    expect(w.equityWeight * equity + (1 - w.equityWeight) * w.costOfDebt * (1 - EX.tax)).toBeCloseTo(EX.wacc, 10)
  })

  it('keeps the example inside the 3% terminal-growth cap the page states', () => {
    expect(Math.max(EX.growth, EX.impliedGrowth)).toBeLessThanOrEqual(0.03)
  })

  it('present values, terminal value and bridge add up exactly as shown', () => {
    expect(EX.fcff.map((f, i) => Math.round(f / (1 + EX.wacc) ** (i + 1)))).toEqual(EX.pv)
    const tv = (EX.fcff[4] * (1 + EX.growth)) / (EX.wacc - EX.growth)
    expect(Math.round(tv)).toBe(EX.terminalValue)
    expect(Math.round(tv / (1 + EX.wacc) ** 5)).toBe(EX.pvTerminal)
    expect(sum(EX.pv) + EX.pvTerminal).toBe(EX.enterpriseValue)
    expect(EX.enterpriseValue - EX.debt - EX.leases + EX.cash + EX.stakes).toBe(EX.equity)
    expect(EX.equity / EX.shares).toBe(EX.value)
  })

  it('the reverse-DCF growth reproduces the price, and the histogram has 100 draws', () => {
    expect(perShare(EX.impliedGrowth)).toBeCloseTo(EX.price, 0) // "about": within 50 cents
    expect(sum(EX.draws.map((d) => d.count))).toBe(100)
    expect(EX.bank.book + EX.bank.excess).toBe(EX.bank.value)
  })
})

describe('visual methodology page', () => {
  it('gives every model step a picture with a text alternative', () => {
    render(<MemoryRouter><MethodologyPage /></MemoryRouter>)
    for (const id of ['m-dcf', 'm-wacc', 'm-terminal', 'm-bridge', 'm-verdict', 'm-reverse', 'm-mc', 'm-rel', 'm-ri']) {
      const section = document.getElementById(id)?.closest('section')
      const pictures = section?.querySelectorAll('[role="img"]') ?? []
      expect(pictures.length, id).toBeGreaterThan(0)
      pictures.forEach((p) => expect(p.getAttribute('aria-label')?.length, id).toBeGreaterThan(20))
    }
  })

  it('shows where the terminal value comes from, step by step', () => {
    render(<MemoryRouter><MethodologyPage /></MemoryRouter>)
    const text = document.getElementById('m-terminal')?.closest('section')?.textContent ?? ''
    for (const s of ['$120 × 1.02 = $122.40', '$122.40 ÷ (10% − 2%) = $1,530', '$1,530 ÷ 1.10^5 = $950']) expect(text).toContain(s)
  })

  it('says the example is made up and keeps the statements behind the pictures', () => {
    render(<MemoryRouter><MethodologyPage /></MemoryRouter>)
    expect(screen.getAllByText(/made-up company/i).length).toBeGreaterThan(0)
    const text = document.body.textContent ?? ''
    for (const s of ['Stock-based compensation is treated as a cost', 'Bear, base and bull scenarios are weighted 25% / 50% / 25%',
      'They change revenue growth, margins and the exit multiple only', 'growth never above the risk-free rate or 3%',
      'two-thirds the company', 'beta moves toward 1.0 from either side',
      'the weights use market values', 'Draws that break the model', 'point-in-time backtest of about 190 large US companies'])
      expect(text).toContain(s)
  })
})
