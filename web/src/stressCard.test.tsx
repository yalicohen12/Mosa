import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Assumptions, StressReport } from './api/types'
import company from './fixtures/company.json'
import stress from './fixtures/stress.json'

const report = stress as unknown as StressReport
const getStress = vi.fn(async () => report)
vi.mock('./api/client', () => ({ getStress: (...a: unknown[]) => (getStress as (...x: unknown[]) => Promise<StressReport>)(...a) }))
const { StressCard } = await import('./components/StressCard')

afterEach(() => { cleanup(); getStress.mockClear() })
const base = (company as unknown as { default_assumptions: { base: Assumptions } }).default_assumptions.base

describe('stress card (#108)', () => {
  it('runs on demand and lists each shock with its value change; Use inputs applies the stressed assumptions', async () => {
    const onApply = vi.fn()
    render(<StressCard ticker="AAPL" assumptions={base} onApply={onApply} />)
    expect(getStress).not.toHaveBeenCalled()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Run stress tests' })) })
    await waitFor(() => expect(screen.getByRole('table', { name: 'Stress test results' })).toBeTruthy())
    for (const x of report.results) expect(screen.getByText(x.plan.label)).toBeTruthy()
    expect(screen.getAllByRole('row').length).toBe(report.results.length + 2) // header + your inputs + shocks
    fireEvent.click(screen.getByRole('button', { name: `Use the ${report.results[0].plan.label} inputs` }))
    expect(onApply).toHaveBeenCalledWith(report.results[0].assumptions)
  })
  it('says when the inputs changed after the run', async () => {
    const { rerender } = render(<StressCard ticker="AAPL" assumptions={base} onApply={() => {}} />)
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Run stress tests' })) })
    await waitFor(() => screen.getByRole('table', { name: 'Stress test results' }))
    rerender(<StressCard ticker="AAPL" assumptions={{ ...base, wacc_override: 0.1 }} onApply={() => {}} />)
    expect(screen.getByRole('status').textContent).toMatch(/inputs changed/)
  })
})
