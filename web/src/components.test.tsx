import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { Provenance } from './components/SliderField'
import { ScenarioStatus } from './components/ScenarioStatus'
import { SearchCombobox } from './components/SearchCombobox'
import { NotifyHost } from './lib/notify'

// sonner removes a dismissed toast on a ~200 ms timer; let those timers run while jsdom still exists, or they fire after
// the environment is torn down and fail the run with "window is not defined" (seen in CI)
afterAll(async () => {
  const { toast } = await import('sonner')
  toast.dismiss()
  await new Promise((r) => setTimeout(r, 500))
})

// jsdom lacks what cmdk, Radix and sonner measure with
beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  Element.prototype.scrollIntoView ??= () => {}
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(cleanup)

const search = vi.hoisted(() => ({ result: { data: undefined as { ticker: string; name: string }[] | undefined, isFetching: false, error: null as Error | null, settled: true } }))
vi.mock('./hooks', () => ({ useTickerSearch: () => search.result }))

const Where = () => <div data-testid="where">{useLocation().pathname}</div>
const renderSearch = () => render(
  <MemoryRouter initialEntries={['/']}>
    <Routes><Route path="*" element={<><SearchCombobox /><Where /></>} /></Routes>
  </MemoryRouter>,
)
const type = (v: string) => fireEvent.change(screen.getByRole('combobox'), { target: { value: v } })

describe('search combobox', () => {
  it('is an ARIA combobox with listbox options for settled hits', () => {
    search.result = { data: [{ ticker: 'AAPL', name: 'Apple Inc.' }, { ticker: 'AAPLX', name: 'Other' }], isFetching: false, error: null, settled: true }
    renderSearch()
    type('aapl')
    expect(screen.getByRole('combobox').getAttribute('aria-expanded')).toBe('true')
    expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['AAPL Apple Inc.', 'AAPLX Other'])
  })
  it('Enter on stale hits opens what was typed (the stale hit is not even listed)', () => {
    search.result = { data: [{ ticker: 'AAPL', name: 'Apple Inc.' }], isFetching: true, error: null, settled: false }
    renderSearch()
    type('msft')
    expect(screen.queryAllByRole('option')).toHaveLength(0)
    fireEvent.keyDown(screen.getByRole('combobox'), { key: 'Enter' })
    expect(screen.getByTestId('where').textContent).toBe('/c/MSFT')
  })
  it('once settled, Enter opens the exact match, and Down + Enter opens the next hit', async () => {
    search.result = { data: [{ ticker: 'AAPLX', name: 'Other' }, { ticker: 'AAPL', name: 'Apple Inc.' }], isFetching: false, error: null, settled: true }
    renderSearch()
    type('aapl')
    await waitFor(() => expect(screen.getAllByRole('option').find((o) => o.getAttribute('aria-selected') === 'true')?.textContent).toMatch(/^AAPL Apple/))
    fireEvent.keyDown(screen.getByRole('combobox'), { key: 'ArrowDown' })
    await waitFor(() => expect(screen.getAllByRole('option')[1].getAttribute('aria-selected')).toBe('true'))
    fireEvent.keyDown(screen.getByRole('combobox'), { key: 'Enter' })
    expect(screen.getByTestId('where').textContent).toBe('/c/AAPLX')
  })
})

describe('provenance popover', () => {
  it('opens from the keyboard-reachable button and closes on Escape', async () => {
    render(<Provenance text="Damodaran industry median, clamped to the guardrail" />)
    const btn = screen.getByRole('button', { name: /Source: Damodaran/ })
    fireEvent.click(btn)
    const dlg = await screen.findByRole('dialog')
    expect(dlg.textContent).toContain('clamped to the guardrail')
    fireEvent.keyDown(dlg, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })
})

describe('scenario undo toast', () => {
  it('offers Undo as a toast while there is something to undo, and Undo calls back', async () => {
    const onUndo = vi.fn()
    render(<><NotifyHost /><ScenarioStatus scenario="bull" origin="bull" canUndo onUndo={onUndo} onResetScenario={() => {}} /></>)
    expect(await screen.findByText('Your edits were replaced.')).toBeTruthy()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Undo' })) })
    expect(onUndo).toHaveBeenCalled()
  })
  it('shows the modified badge only for custom inputs', () => {
    const { rerender } = render(<ScenarioStatus scenario="custom" origin="base" canUndo={false} onUndo={() => {}} onResetScenario={() => {}} />)
    expect(screen.getByText('Modified from Base')).toBeTruthy()
    rerender(<ScenarioStatus scenario="base" origin="base" canUndo={false} onUndo={() => {}} onResetScenario={() => {}} />)
    expect(screen.queryByText(/Modified from/)).toBeNull()
  })
})
