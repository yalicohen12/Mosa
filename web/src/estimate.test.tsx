import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import type { Assumptions, CompanyReady, SensitivityGrid } from './api/types'
import { CompanyHeaderView } from './components/Header'
import { bilinear, gridEstimate } from './estimate'
import company from './fixtures/company.json'

afterEach(cleanup)
const co = company as unknown as CompanyReady
const a = { ...co.default_assumptions.base, wacc_override: 0.09, terminal_growth: 0.025 } as Assumptions
// 3 x 3 around wacc 9% / g 2.5%; value falls with WACC, rises with g; values[yi][xi]
const grid: SensitivityGrid = {
  x: { param: 'wacc', values: [0.085, 0.09, 0.095] }, y: { param: 'terminal_growth', values: [0.0275, 0.025, 0.0225] },
  values: [[130, 120, 112], [120, 110, 102], [111, 102, null]], upside: [[0, 0, 0], [0, 0, 0], [0, 0, 0]], price: 100, base_cell: [1, 1],
}

describe('grid estimate while dragging (#69)', () => {
  it('interpolates inside the grid, including descending axes', () => {
    expect(bilinear(grid, 0.09, 0.025)).toBe(110)
    expect(bilinear(grid, 0.0875, 0.025)).toBeCloseTo(115, 9)
    expect(bilinear(grid, 0.09, 0.02625)).toBeCloseTo(115, 9)
  })
  it('no estimate outside the grid or next to an infeasible cell', () => {
    expect(bilinear(grid, 0.08, 0.025)).toBeNull()
    expect(bilinear(grid, 0.0925, 0.02375)).toBeNull() // corner (0.095, 0.0225) is n/a
  })
  it('only a WACC / terminal-growth change is estimated', () => {
    expect(gridEstimate(grid, a, { ...a, wacc_override: 0.0875 })).toBeCloseTo(115, 9)
    expect(gridEstimate(grid, a, { ...a, terminal_growth: 0.02625 })).toBeCloseTo(115, 9)
    expect(gridEstimate(grid, a, a)).toBeNull() // nothing pending
    expect(gridEstimate(grid, a, { ...a, wacc_override: 0.0875, revenue_growth_y1: 0.2 })).toBeNull()
    expect(gridEstimate(grid, a, { ...a, wacc_override: null })).toBeNull() // override switched off: WACC unknown
    expect(gridEstimate(grid, null, a)).toBeNull()
  })
  it('header shows the estimate with a marker, and the value once confirmed', () => {
    const store = { scenario: 'custom' as const, origin: 'base' as const, prev: null, undo: () => {}, reset: () => {}, applyScenario: () => {} }
    const view = (estimate: number | null) => render(<MemoryRouter><CompanyHeaderView company={co} notes={[]} model="fcff" value={110} upside={0.1} mos={0.09} store={store} estimate={estimate} /></MemoryRouter>)
    view(115)
    expect(screen.getByText('Estimate')).toBeTruthy()
    cleanup()
    view(null)
    expect(screen.queryByText('Estimate')).toBeNull()
  })
})
