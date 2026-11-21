import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { HowLink } from './components/HowLink'
import { METHOD } from './methodAnchors'
import { RouteFocus } from './components/RouteFocus'
import MethodologyPage from './pages/MethodologyPage'

afterEach(cleanup)

describe('methodology deep links (#22)', () => {
  it('every anchor a headline number links to exists on the methodology page', () => {
    render(<MemoryRouter><MethodologyPage /></MemoryRouter>)
    for (const id of Object.values(METHOD)) expect(document.getElementById(id), id).not.toBeNull()
  })

  it('a how-link names what it explains and points at its anchor', () => {
    render(<MemoryRouter><HowLink to={METHOD.mc} what="the probability that value exceeds price" /></MemoryRouter>)
    const a = screen.getByRole('link', { name: 'How the probability that value exceeds price is computed' })
    expect(a.getAttribute('href')).toBe('/methodology#m-mc')
  })

  it('opening /methodology#m-wacc focuses that section, even on first load', async () => {
    render(<MemoryRouter initialEntries={['/methodology#m-wacc']}><MethodologyPage /><RouteFocus /></MemoryRouter>)
    await waitFor(() => expect(document.activeElement?.id).toBe('m-wacc'))
  })

  it('shows the key formulas as text', () => {
    render(<MemoryRouter><MethodologyPage /></MemoryRouter>)
    expect(screen.getByText(/WACC = E\/V × cost of equity/)).toBeTruthy()
    expect(screen.getByText(/Terminal value \(Gordon\) = FCFF\(N\+1\)/)).toBeTruthy()
  })
})
