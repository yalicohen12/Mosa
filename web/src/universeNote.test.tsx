import { render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import { UNIVERSES, UniverseNote } from './components/portfolio/UniverseNote'

it('sp500_all is selectable and its note shows the biases and the skipped-by-reason funnel', () => {
  expect(UNIVERSES.some(([v, l]) => v === 'sp500_all' && /no reliability filter/.test(l))).toBe(true)
  render(<UniverseNote u={{ mode: 'sp500_all', requested: 503, built: 400, skipped_by_reason: { 'unsupported: REIT or insurer (no model built)': 30 } }} used={400} delisted={[]} />)
  const t = screen.getByTestId('universe-note').textContent ?? ''
  expect(t).toMatch(/not point-in-time/)
  expect(t).toMatch(/Of 503 companies, 400 have a value history/)
  expect(t).toMatch(/30 unsupported: REIT or insurer/)
})
