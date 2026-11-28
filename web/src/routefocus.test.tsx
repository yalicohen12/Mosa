import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { Link, MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { RouteFocus } from './components/RouteFocus'
import { pageKey } from './pageKey'

afterEach(cleanup)

function Late() { // heading that appears only after "data" loads, like the company page
  const [ready, setReady] = useState(false)
  return <main>{ready ? <h1>AAPL Apple</h1> : <button onClick={() => setReady(true)}>load</button>}</main>
}

const app = () => render(
  <MemoryRouter initialEntries={['/']}>
    <Routes>
      <Route path="/" element={<main><h1>Search</h1><Link to="/c/AAPL/summary">go</Link><input aria-label="q" /></main>} />
      <Route path="/c/:ticker/:tab?" element={<><Late /><Link to="/c/AAPL/mc">mc tab</Link></>} />
    </Routes>
    <RouteFocus />
  </MemoryRouter>,
)

describe('focus after navigation (#79)', () => {
  it('page key ignores the company tab', () => {
    expect(pageKey('/c/aapl/mc')).toBe(pageKey('/c/AAPL/summary'))
    expect(pageKey('/c/AAPL')).toBe('/C/AAPL')
    expect(pageKey('/methodology')).not.toBe(pageKey('/'))
  })

  it('does not move focus on first load', () => {
    app()
    expect(document.activeElement).toBe(document.body)
  })

  it('focuses the new page heading once it renders, but not on a tab switch', async () => {
    app()
    fireEvent.click(screen.getByText('go'))
    expect(document.activeElement?.tagName).not.toBe('H1')
    await act(async () => { fireEvent.click(screen.getByText('load')); await Promise.resolve() })
    const h = screen.getByRole('heading', { level: 1 })
    expect(document.activeElement).toBe(h)
    expect(h.getAttribute('tabindex')).toBe('-1')
    const tab = screen.getByText('mc tab')
    tab.focus()
    fireEvent.click(tab)
    expect(document.activeElement).toBe(tab)
  })
})
