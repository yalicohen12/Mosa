import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import type { CompanyReady } from './api/types'
import { AssumptionPanel } from './components/AssumptionPanel'
import { PctCell } from './components/SliderField'
import fixture from './fixtures/company.json'
import { useAssumptions } from './store'

const co = fixture as unknown as CompanyReady
// the panel fetches base rates; queries stay disabled here, the strips have their own tests
const renderPanel = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })}><AssumptionPanel company={co} errors={{}} /></QueryClientProvider>,
)
beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(cleanup)

describe('per-year growth cells (#150)', () => {
  it('stores a typed negative rate and never commits a partial value', () => {
    const onChange = vi.fn()
    render(<PctCell label="Y3" value={0.04} onChange={onChange} />)
    const box = screen.getByLabelText('Y3')
    fireEvent.change(box, { target: { value: '-' } })
    expect(onChange).not.toHaveBeenCalled()
    expect(box.getAttribute('aria-invalid')).toBe('true')
    fireEvent.change(box, { target: { value: '-5' } })
    expect(onChange).toHaveBeenLastCalledWith(-0.05)
    fireEvent.change(box, { target: { value: '' } })
    expect(onChange).toHaveBeenCalledTimes(1)
    fireEvent.blur(box)
    expect((box as HTMLInputElement).value).toBe('4')
  })
})

describe('per-year growth bounds (#96)', () => {
  it('never sends a value outside the server limits and snaps to the bound on blur', () => {
    const onChange = vi.fn()
    render(<PctCell label="Y2" value={0.04} min={-0.5} max={1} onChange={onChange} />)
    const box = screen.getByLabelText('Y2')
    fireEvent.change(box, { target: { value: '150' } })
    expect(onChange).not.toHaveBeenCalled()
    expect(box.getAttribute('aria-invalid')).toBe('true')
    expect(screen.getByRole('status').textContent).toBe('-50% to 100%')
    fireEvent.blur(box)
    expect(onChange).toHaveBeenLastCalledWith(1)
    fireEvent.change(box, { target: { value: '-20' } })
    expect(onChange).toHaveBeenLastCalledWith(-0.2)
  })
  it('the panel passes limits.growth_path to every cell', () => {
    localStorage.clear(); useAssumptions.setState({ ticker: null, defaults: null, assumptions: null }); useAssumptions.getState().init('AAPL', co.default_assumptions)
    renderPanel()
    fireEvent.click(screen.getByLabelText('Custom growth per year'))
    const y1 = screen.getByLabelText('Y1')
    fireEvent.change(y1, { target: { value: '500' } })
    expect(y1.getAttribute('aria-invalid')).toBe('true')
    expect(y1.getAttribute('title')).toBe('Allowed: -50% to 100%')
  })
})

describe('custom growth path (#167)', () => {
  beforeEach(() => { localStorage.clear(); useAssumptions.setState({ ticker: null, defaults: null, assumptions: null }); useAssumptions.getState().init('AAPL', co.default_assumptions) })
  it('disables the year-1 and final-year sliders while the path drives growth', () => {
    renderPanel()
    const y1 = () => screen.getByLabelText('Revenue growth, year 1 slider') as HTMLInputElement
    expect(y1().disabled).toBe(false)
    fireEvent.click(screen.getByLabelText('Custom growth per year'))
    expect(y1().disabled).toBe(true)
    expect((screen.getByLabelText('Revenue growth, final year slider') as HTMLInputElement).disabled).toBe(true)
    expect(screen.getByText(/set by the per-year path/)).toBeTruthy()
  })
})
