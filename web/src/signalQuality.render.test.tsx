import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import fixture from './fixtures/ic-backtest.json'

vi.mock('./hooks', () => ({ useIcBacktest: () => ({ data: fixture, isPending: false, isError: false }) }))
vi.mock('./theme', async (orig) => ({ ...(await orig<typeof import('./theme')>()), useChartTheme: () => ({}), useEChart: () => ({ current: null }), useCompact: () => false }))

import { SignalQuality } from './components/SignalQuality'

describe('SignalQuality renders the fixture', () => {
  it('shows summary cards, the sector table with n/a cells, and the method text', () => {
    render(<SignalQuality />)
    expect(screen.getByTestId('ic-cards').textContent).toMatch(/Newey-West/)
    const sectors = screen.getByTestId('ic-sectors')
    expect(sectors.querySelectorAll('tbody tr')).toHaveLength(fixture.sectors.length)
    expect(screen.getAllByText(/Survivorship bias/).length).toBeGreaterThan(0)
    expect(screen.getByTestId('ic-bound').querySelectorAll('tbody tr')).toHaveLength(fixture.bound.filter((b) => b.months === 12).length)
  })
})
