import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { Assumptions, ValuationResult } from './api/types'
import { ImpliedRonic } from './components/AssumptionPanel'
import valuation from './fixtures/valuation.json'

afterEach(cleanup)

const base = valuation as unknown as ValuationResult
const a = { terminal_growth: 0.03, terminal_wacc_delta: 0 } as Assumptions
const withRonic = (r: number | null): ValuationResult => ({ ...base, wacc: 0.1, terminal: { ...base.terminal, implied_ronic: r } })

describe('implied return on new capital (#84)', () => {
  it('states the implied return against the terminal discount rate', () => {
    render(<ImpliedRonic result={withRonic(0.15)} a={a} />)
    expect(screen.getByRole('note').textContent).toMatch(/15\.0%, 1\.5× the 10\.0% terminal discount rate\.$/)
  })
  it('flags a return over 3x the discount rate', () => {
    render(<ImpliedRonic result={withRonic(0.35)} a={a} />)
    expect(screen.getByRole('note').textContent).toContain('Growth is nearly free')
  })
  it('says growth is free when there is no net reinvestment', () => {
    render(<ImpliedRonic result={withRonic(null)} a={a} />)
    expect(screen.getByRole('note').textContent).toContain('unbounded')
  })
  it('shows nothing without terminal growth', () => {
    const { container } = render(<ImpliedRonic result={withRonic(0.15)} a={{ ...a, terminal_growth: 0 }} />)
    expect(container.textContent).toBe('')
  })
})
