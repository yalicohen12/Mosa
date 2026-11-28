import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import fixture from './fixtures/portfolio-backtest.json'
import { PortfolioBacktest } from './components/PortfolioBacktest'

const api = vi.hoisted(() => ({ get: vi.fn() }))
vi.mock('./api/client', async (orig) => ({ ...(await orig<typeof import('./api/client')>()), getPortfolioBacktest: api.get, getOptimised: vi.fn(async () => null) }))
// the charts are not what is tested here (echarts-render.test.ts renders them for real)
vi.mock('./theme', async (orig) => ({ ...(await orig<typeof import('./theme')>()), useEChart: () => undefined, useChartTheme: () => new Proxy({}, { get: () => '#888' }) }))

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(() => { cleanup(); api.get.mockReset() })

const renderIt = () => render(<QueryClientProvider client={new QueryClient()}><PortfolioBacktest /></QueryClientProvider>)

describe('portfolio backtest page', () => {
  it('shows a row per horizon, and re-queries when the tickers are submitted', async () => {
    api.get.mockResolvedValue(fixture)
    renderIt()
    expect(await screen.findByText('10 years')).toBeTruthy()
    for (const y of ['1 years', '3 years', '5 years']) expect(screen.getByText(y)).toBeTruthy()
    expect(screen.getByText('1 companies left out')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Tickers'), { target: { value: 'aapl, ko' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run on these' }))
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith(expect.objectContaining({ tickers: 'AAPL, KO' }), expect.anything()))
  })

  it('says how many companies are still being prepared', async () => {
    api.get.mockResolvedValue({ ...fixture, used: ['AAPL'], skipped: {}, pending: ['KO', 'XOM'], horizons: [] })
    renderIt()
    expect(await screen.findByRole('status')).toHaveProperty('textContent', expect.stringContaining('1 of 3 ready'))
  })
})
