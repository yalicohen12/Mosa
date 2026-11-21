import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { MCResult, MCVarName } from './api/types'
import { ChangeMyMind } from './components/ChangeMyMind'
import fixture from './fixtures/mc-result.json'
import { MC_VARS } from './mc'
import { changeMyMind, type Breakeven } from './narrative'

afterEach(cleanup)
const mc = fixture as unknown as MCResult
const fromMC = (r: MCResult): Breakeven[] => Object.entries(r.breakeven ?? {}).map(([k, s]) => ({
  key: k, label: MC_VARS[k as MCVarName].label, unit: MC_VARS[k as MCVarName].unit, implied: s.solved ? s.implied ?? null : null, current: s.current,
}))

describe('what would change my mind (#99)', () => {
  it('AAPL fixture: one sentence per solvable assumption plus one for the rest, closest first', () => {
    const lines = changeMyMind(mc.price, fromMC(mc))
    expect(lines.length).toBeGreaterThanOrEqual(3)
    // WACC 9.6% -> 5.9% is 3.8 pt of a 22 pt range (17%); growth 7% -> 26% is 19 pt of 90 pt (21%): WACC first
    expect(lines[0]).toBe('The value would match the $349.21 price if WACC fell from your 9.6% to 5.9% (3.8 pt).')
    expect(lines[1]).toMatch(/^The value would match the \$349\.21 price if year-1 revenue growth rose from your 7\.0% to 26\.2% \(19\.2 pt\)\.$/)
    expect(lines[2]).toBe('No change in target EBIT margin or terminal growth alone, within its allowed range, closes the gap.')
  })
  it('formats multiples and a value already at the implied level', () => {
    const rows: Breakeven[] = [
      { key: 'exit_ebitda_multiple', label: 'Exit EBITDA multiple', unit: 'x', implied: 14.25, current: 12 },
      { key: 'terminal_growth', label: 'Terminal growth', unit: 'pct', implied: 0.025, current: 0.0252 },
    ]
    const lines = changeMyMind(100, rows)
    expect(lines[0]).toBe('Terminal growth is already at the level the $100.00 price implies (2.5%).')
    expect(lines[1]).toBe('The value would match the $100.00 price if exit EBITDA multiple rose from your 12.0x to 14.3x (2.3x).')
  })
  it('no price or no breakeven: nothing to show, not an error', () => {
    expect(changeMyMind(null, fromMC(mc))).toEqual([])
    expect(changeMyMind(100, [])).toEqual([])
    const { container } = render(<ChangeMyMind price={null} rows={fromMC(mc)} />)
    expect(container.innerHTML).toBe('')
  })
  it('renders as a labelled list', () => {
    render(<ChangeMyMind price={mc.price} rows={fromMC(mc)} />)
    expect(screen.getByRole('region', { name: 'What would change my mind' })).toBeTruthy()
    expect(screen.getAllByRole('listitem').length).toBe(3)
  })
})
