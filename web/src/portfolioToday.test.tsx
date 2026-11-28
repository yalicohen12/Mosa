import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import fixture from './fixtures/portfolio-today.json'
import { PortfolioToday } from './components/PortfolioToday'

const api = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('./api/client', async (orig) => ({ ...(await orig<typeof import('./api/client')>()), getPortfolioToday: api.get }))
afterEach(() => { cleanup(); api.get.mockReset() })

describe('portfolio today', () => {
  it('lists picks as links, the mix, near misses and the caution, and re-queries on update', async () => {
    api.get.mockResolvedValue(fixture)
    render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><PortfolioToday /></QueryClientProvider></MemoryRouter>)
    expect((await screen.findByRole('link', { name: 'KO' })).getAttribute('href')).toBe('/c/KO')
    expect(screen.getByTestId('summary').textContent).toContain('9 of 120 stocks qualify')
    expect(screen.getByTestId('mix').textContent).toContain('Energy')
    expect(screen.getByTestId('misses').textContent).toContain('short of the buy line')
    expect(screen.getByTestId('caution').textContent).toContain('unproven')
    expect(screen.queryByLabelText('Strategy')).toBeNull()
    fireEvent.change(screen.getByLabelText('Slots'), { target: { value: '5' } })
    fireEvent.click(screen.getByRole('button', { name: 'Update portfolio' }))
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith(expect.objectContaining({ slots: 5 }), expect.anything()))
  })
})
