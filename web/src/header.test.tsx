import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it } from 'vitest'
import { CompanyHeaderView } from './components/Header'

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(cleanup)

const company = { ticker: 'AAPL', name: 'Apple', sector: 'Tech', industry: 'Hardware', as_of: '2026-11-20', price: 100, scenario_values: { bear: 80, base: 100, bull: 120, blended: 100 } }
const store = { scenario: 'custom' as const, origin: 'base' as const, prev: null, undo() {}, reset() {}, applyScenario() {} }
const view = (invalid: boolean) => render(<CompanyHeaderView company={company} notes={[]} valueLabel="DCF value" value={187} upside={0.12} mos={0.1} invalid={invalid} store={store} />)

describe('header with rejected inputs (#95)', () => {
  it('badges the numbers as coming from the last valid inputs', () => {
    view(true)
    expect(screen.getByText('Last valid inputs')).toBeTruthy()
  })
  it('shows no badge when the inputs are valid', () => {
    view(false)
    expect(screen.queryByText('Last valid inputs')).toBeNull()
  })
})
