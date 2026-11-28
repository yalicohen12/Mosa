import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { PaletteHost } from './components/PaletteHost'
import { companyRoute, isTyping, tickerPath } from './shortcuts'
import { useCompanyKeys } from './useCompanyKeys'

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  Element.prototype.scrollIntoView ??= function () {}
})
afterEach(cleanup)

const Where = () => <div data-testid="where">{useLocation().pathname}</div>
const wrap = (ui: React.ReactNode, at = '/') => render(
  <QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={[at]}>{ui}<Where /></MemoryRouter></QueryClientProvider>,
)
const key = (k: string, opts: KeyboardEventInit = {}) => act(() => { window.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true, ...opts })) })

describe('keyboard helpers (#73)', () => {
  it('opening a ticker keeps the current tab, and only real tabs', () => {
    expect(tickerPath('msft', '/c/AAPL/mc')).toBe('/c/MSFT/mc')
    expect(tickerPath('MSFT', '/c/AAPL')).toBe('/c/MSFT')
    expect(tickerPath('MSFT', '/c/AAPL/nonsense')).toBe('/c/MSFT')
    expect(tickerPath('BRK.B', '/methodology')).toBe('/c/BRK.B')
  })
  it('parses company routes', () => {
    expect(companyRoute('/c/aapl/dcf')).toEqual({ ticker: 'AAPL', tab: 'dcf' })
    expect(companyRoute('/glossary')).toBeNull()
  })
  it('treats inputs as typing', () => {
    const i = document.createElement('input'); document.body.append(i)
    expect(isTyping(i)).toBe(true)
    expect(isTyping(document.body)).toBe(false)
    i.remove()
  })
})

// The palette is lazy-loaded; under a busy CI runner the chunk can take longer than testing-library's 1 s default.
const LAZY = { timeout: 5000 }

describe('command palette (#73)', () => {
  it('Ctrl+K, type, Enter lands on the same tab of the typed ticker', async () => {
    wrap(<PaletteHost />, '/c/AAPL/mc')
    key('k', { ctrlKey: true })
    const input = await screen.findByRole('combobox', { name: 'Ticker, company or action' }, LAZY)
    fireEvent.change(input, { target: { value: 'msft' } })
    fireEvent.keyDown(input, { key: 'Enter' })
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/c/MSFT/mc'), LAZY)
    expect(screen.queryByRole('dialog')).toBeNull()
  })
  it('Escape closes it and returns focus to where it was', async () => {
    wrap(<><button>before</button><PaletteHost /></>)
    const btn = screen.getByRole('button', { name: 'before' })
    btn.focus()
    key('k', { metaKey: true })
    const dlg = await screen.findByRole('dialog', {}, LAZY)
    fireEvent.keyDown(dlg, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    await waitFor(() => expect(document.activeElement).toBe(btn))
  })
  it('"?" opens the shortcut sheet, but not while typing', async () => {
    wrap(<><input aria-label="field" /><PaletteHost /></>)
    screen.getByRole('textbox', { name: 'field' }).focus()
    key('?')
    expect(screen.queryByRole('dialog')).toBeNull()
    ;(document.activeElement as HTMLElement).blur()
    key('?')
    expect(await screen.findByRole('dialog', { name: 'Keyboard shortcuts' }, LAZY)).toBeTruthy()
  })
})

describe('company keys (#73)', () => {
  const Keys = ({ apply }: { apply: (s: 'bear' | 'base' | 'bull') => void }) => { useCompanyKeys('AAPL', apply); return null }
  it('number keys switch tabs and B/N/U apply scenarios', async () => {
    const apply = vi.fn()
    wrap(<Keys apply={apply} />, '/c/AAPL/summary')
    key('3')
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('/c/AAPL/dcf'))
    key('u'); key('B')
    expect(apply.mock.calls).toEqual([['bull'], ['bear']])
  })
  it('ignores keys with a modifier', () => {
    const apply = vi.fn()
    wrap(<Keys apply={apply} />, '/c/AAPL/summary')
    key('b', { ctrlKey: true })
    expect(apply).not.toHaveBeenCalled()
  })
})
