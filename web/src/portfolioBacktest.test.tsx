import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import fixture from './fixtures/portfolio-backtest.json'
import placebo from './fixtures/portfolio-placebo.json'
import { PortfolioBacktest } from './components/PortfolioBacktest'

const api = vi.hoisted(() => ({ get: vi.fn(), walk: vi.fn(), placebo: vi.fn() }))
vi.mock('./api/client', async (orig) => ({ ...(await orig<typeof import('./api/client')>()), getPortfolioBacktest: api.get, getSweep: vi.fn(async () => null), getPlacebo: api.placebo, getTradeWalk: api.walk }))
// the charts are not what is tested here (echarts-render.test.ts renders them for real)
vi.mock('./theme', async (orig) => ({ ...(await orig<typeof import('./theme')>()), useEChart: () => undefined, useChartTheme: () => new Proxy({}, { get: () => '#888' }) }))

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(() => { cleanup(); api.get.mockReset(); api.walk.mockReset(); api.placebo.mockReset() })

const renderIt = () => render(<QueryClientProvider client={new QueryClient()}><PortfolioBacktest /></QueryClientProvider>)

describe('portfolio backtest page', () => {
  it('shows a row per horizon, and re-queries when the tickers are submitted', async () => {
    api.get.mockResolvedValue(fixture)
    renderIt()
    expect(await screen.findByRole('radio', { name: '10y' })).toBeTruthy()
    for (const y of ['1y', '3y', '5y']) expect(screen.getByRole('radio', { name: y })).toBeTruthy()
    for (const n of ['S&P 500', 'Nasdaq 100', 'Same companies, held']) expect(screen.getAllByText(n).length).toBeGreaterThan(0)
    expect(screen.getByText('1 companies left out')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Tickers'), { target: { value: 'aapl, ko' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run backtest' }))
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith(expect.objectContaining({ tickers: 'AAPL, KO' }), expect.anything()))
  })

  it('shows the equal-weight S&P 500 and the random-signal luck check', async () => {
    api.get.mockResolvedValue(fixture)
    api.placebo.mockResolvedValue(placebo)
    renderIt()
    await screen.findByRole('radio', { name: '10y' })
    expect(screen.getAllByText('S&P 500 equal weight').length).toBeGreaterThan(0)
    expect((await screen.findByTestId('placebo')).textContent).toContain('beat 27 of 30 random runs')
    expect(api.placebo).toHaveBeenCalledWith(expect.objectContaining({ slots: 10 }), 5, expect.anything())
  })

  it('holds edits as a draft until Run is pressed', async () => {
    api.get.mockResolvedValue(fixture)
    renderIt()
    await screen.findByRole('radio', { name: '10y' })
    const calls = api.get.mock.calls.length
    fireEvent.change(screen.getByLabelText('Slots'), { target: { value: '5' } })
    expect(screen.getByText('Settings changed: press Run to apply.')).toBeTruthy()
    expect(api.get.mock.calls.length).toBe(calls)
    fireEvent.click(screen.getByRole('button', { name: 'Run backtest' }))
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith(expect.objectContaining({ slots: 5 }), expect.anything()))
  })

  it('says how many companies are still being prepared', async () => {
    api.get.mockResolvedValue({ ...fixture, used: ['AAPL'], skipped: {}, pending: ['KO', 'XOM'], horizons: [] })
    renderIt()
    expect(await screen.findByRole('status')).toHaveProperty('textContent', expect.stringContaining('1 of 3 ready'))
  })
})

describe('scope and the mirrored rule', () => {
  it('sends the scope and invert flag, and labels the mirrored run', async () => {
    api.get.mockResolvedValue(fixture)
    renderIt()
    await screen.findByRole('radio', { name: '10y' })
    expect((screen.getByLabelText('Scope') as HTMLSelectElement).textContent).toContain('S&P 500 only (2)')
    fireEvent.change(screen.getByLabelText('Scope'), { target: { value: 'nasdaq100' } })
    fireEvent.change(screen.getByLabelText('Strategy'), { target: { value: 'inverse' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run backtest' }))
    await waitFor(() => expect(api.get).toHaveBeenLastCalledWith(expect.objectContaining({ scope: 'nasdaq100', invert: true }), expect.anything()))
    expect(await screen.findByText(/mirror image of the real rule/)).toBeTruthy()
  })
})

describe('trade explorer', () => {
  const tr = (ticker: string, buy: string, sell: string, sp: number) => ({ ticker, buy_date: buy, buy_price: 10, sell_date: sell, sell_price: sp, open: false, mark: null })
  const data = () => ({ ...fixture, sectors: { AAPL: 'Technology', MSFT: 'Technology', KO: 'Consumer Defensive' },
    horizons: fixture.horizons.map((h) => ({ ...h, portfolio: { ...h.portfolio, trades: [tr('AAPL', '2024-01-01', '2024-05-01', 12), tr('MSFT', '2024-02-01', '2024-06-01', 13), tr('KO', '2024-03-01', '2024-09-01', 20)] } })) })

  it('opens the best stock first, switches on click, and shows every stock of a clicked sector', async () => {
    api.get.mockResolvedValue(data())
    api.walk.mockResolvedValue({ ticker: 'X', points: [] })
    renderIt()
    await waitFor(() => expect(api.walk).toHaveBeenCalledWith('KO', 5, expect.anything())) // +100% beats +20% and +30%
    fireEvent.click(screen.getByRole('button', { name: /AAPL/ }))
    await waitFor(() => expect(api.walk).toHaveBeenCalledWith('AAPL', 5, expect.anything()))
    fireEvent.click(screen.getByRole('radio', { name: 'Sectors' }))
    fireEvent.click(await screen.findByRole('button', { name: /Technology/ }))
    await waitFor(() => { expect(api.walk).toHaveBeenCalledWith('MSFT', 5, expect.anything()) })
    expect(screen.getByText(/2 stocks traded/)).toBeTruthy()
  })
})
