import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it } from 'vitest'
import type { SensitivityGrid } from './api/types'
import { SensitivityHeatmap } from './components/SensitivityHeatmap'

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(cleanup)

const grid: SensitivityGrid = {
  x: { param: 'wacc', values: [0.08, 0.09] }, y: { param: 'terminal_growth', values: [0.04, 0.05] },
  values: [[100, 120], [null, null]], upside: [[-0.1, 0.1], [null, null]], price: 110, base_cell: [0, 1],
  na_reason: [[null, null], ['growth_above_risk_free', 'growth_above_risk_free']],
}

describe('sensitivity n/a cells (#266)', () => {
  it('explains empty cells in the legend and in the table twin', () => {
    render(<SensitivityHeatmap grid={grid} stale={false} onPick={() => {}} />)
    expect(screen.getByText(/n\/a: terminal growth is above the risk-free rate/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'View as table' }))
    const cell = screen.getAllByRole('button', { name: /not available, terminal growth is above the risk-free rate/ })
    expect(cell).toHaveLength(2)
    expect((cell[0] as HTMLButtonElement).disabled).toBe(true)
  })
  it('falls back to a generic reason for payloads without codes and shows no legend line when every cell has a value', () => {
    const old = { ...grid, na_reason: undefined }
    render(<SensitivityHeatmap grid={old} stale={false} onPick={() => {}} />)
    expect(screen.getByText(/n\/a: the model has no finite value/)).toBeTruthy()
    cleanup()
    render(<SensitivityHeatmap grid={{ ...grid, values: [[1, 2], [3, 4]], upside: [[0, 0], [0, 0]], na_reason: null }} stale={false} onPick={() => {}} />)
    expect(screen.queryByText(/^n\/a:/)).toBeNull()
  })
})
