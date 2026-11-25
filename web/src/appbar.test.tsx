import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppBar } from './components/AppBar'
import { isCurrent, NAV, OPEN_PALETTE } from './nav'

window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia

afterEach(() => { cleanup(); localStorage.clear(); delete document.documentElement.dataset.theme })

const bar = (path: string) => render(<MemoryRouter initialEntries={[path]}><AppBar /></MemoryRouter>)

describe('AppBar (#394)', () => {
  it('links every NAV page and marks the current one', () => {
    bar('/journal')
    const main = screen.getAllByRole('navigation', { name: 'Main' })[0]
    for (const n of NAV) expect(main.querySelector(`a[href="${n.to}"]`)).not.toBeNull()
    expect(main.querySelector('[aria-current="page"]')?.textContent).toBe('Journal')
  })

  it('sets and stores the theme from the bar', () => {
    bar('/')
    fireEvent.click(screen.getByRole('radio', { name: 'Dark theme' }))
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('mosa:theme')).toBe('dark')
  })

  it('opens the command palette from the search button', () => {
    const spy = vi.fn()
    window.addEventListener(OPEN_PALETTE, spy)
    bar('/')
    fireEvent.click(screen.getByRole('button', { name: /Search ticker/ }))
    expect(spy).toHaveBeenCalledOnce()
    window.removeEventListener(OPEN_PALETTE, spy)
  })

  it('matches Home only on the root path', () => {
    expect(isCurrent('/', '/c/AAPL/summary')).toBe(false)
    expect(isCurrent('/', '/')).toBe(true)
    expect(isCurrent('/settings', '/settings/appearance')).toBe(true)
  })
})
