import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Financials, StatementColumn, StatementLine } from './api/types'
import { cell, columnsFor, growthSeries, median, notesFor, priorYear, sourceText } from './financials'
import fixture from './fixtures/financials.json'

window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia // chart hooks
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
const F = fixture as unknown as Financials
const col = (label: string, kind: StatementColumn['kind'], fy: number, q: number | null, values: Record<string, number | null>, derived = false): StatementColumn =>
  ({ label, kind, end: `${fy}-12-31`, fiscal_year: fy, fiscal_quarter: q, filed: `${fy + 1}-02-01`, derived, values, sources: {} })
const REV: StatementLine = { key: 'revenue', label: 'Revenue', statement: 'income' }
const CASH: StatementLine = { key: 'cash', label: 'Cash', statement: 'balance' }
const SH: StatementLine = { key: 'diluted_shares', label: 'Diluted shares', statement: 'income' }

describe('statement math', () => {
  const cols = [col('FY2023', 'FY', 2023, null, { revenue: 100, total_assets: 400, cash: 40, diluted_shares: 10 }),
    col('FY2024', 'FY', 2024, null, { revenue: 120, total_assets: 500, cash: 50, diluted_shares: 9 }),
    col('TTM', 'TTM', 2025, null, { revenue: 130, total_assets: 520, cash: 52, diluted_shares: 9 })]

  it('common size uses revenue for flows and total assets for the balance sheet; never for share counts', () => {
    expect(cell(REV, cols, 1, 'common')).toBe(1)
    expect(cell(CASH, cols, 1, 'common')).toBe(0.1)
    expect(cell(SH, cols, 1, 'common')).toBeNull()
  })
  it('YoY compares with the prior fiscal year and is blank for TTM and the first column', () => {
    expect(cell(REV, cols, 1, 'yoy')).toBeCloseTo(0.2)
    expect(cell(REV, cols, 0, 'yoy')).toBeNull()
    expect(cell(REV, cols, 2, 'yoy')).toBeNull()
  })
  it('YoY of a negative base keeps the direction of the change', () => {
    const c = [col('FY2023', 'FY', 2023, null, { revenue: -50 }), col('FY2024', 'FY', 2024, null, { revenue: -25 })]
    expect(cell(REV, c, 1, 'yoy')).toBeCloseTo(0.5)
  })
  it('quarterly YoY uses the same fiscal quarter a year earlier', () => {
    const q = [col('Q1 FY2024', 'Q', 2024, 1, { revenue: 10 }), col('Q2 FY2024', 'Q', 2024, 2, { revenue: 11 }), col('Q1 FY2025', 'Q', 2025, 1, { revenue: 12 })]
    expect(priorYear(q, 2)?.label).toBe('Q1 FY2024')
    expect(priorYear(q, 1)).toBeNull()
  })
  it('missing values stay missing in every mode', () => {
    const c = [col('FY2024', 'FY', 2024, null, { revenue: null })]
    for (const m of ['value', 'common', 'yoy'] as const) expect(cell(REV, c, 0, m)).toBeNull()
  })
  it('notes attach to their period, or to every period when they have none', () => {
    const notes = [{ line: 'da', severity: 'warn', message: 'x', period_end: '2024-12-31' }, { line: 'sbc', severity: 'warn', message: 'y', period_end: null }]
    expect(notesFor(notes, 'da', cols[1])).toHaveLength(1)
    expect(notesFor(notes, 'da', cols[0])).toHaveLength(0)
    expect(notesFor(notes, 'sbc', cols[0])).toHaveLength(1)
  })
  it('annual view ends with TTM; quarterly is the quarter list', () => {
    expect(columnsFor(F, 'annual').at(-1)?.label).toBe('TTM')
    expect(columnsFor(F, 'quarterly').every((c) => c.kind === 'Q')).toBe(true)
  })
})

vi.mock('./api/client', async (orig) => ({ ...(await orig<typeof import('./api/client')>()), getFinancials: async () => F }))

describe('Financials tab', () => {
  afterEach(cleanup)
  it('renders the three statements, marks derived quarters and switches period and mode', async () => {
    const { FinancialsTab } = await import('./components/Financials')
    render(<QueryClientProvider client={new QueryClient()}><FinancialsTab ticker="AAPL" /></QueryClientProvider>)
    expect(await screen.findByRole('table', { name: 'Financial statements' })).toBeTruthy()
    for (const h of ['Income statement', 'Balance sheet', 'Cash flow']) expect(screen.getByRole('rowheader', { name: h })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'TTM' })).toBeTruthy()
    fireEvent.click(screen.getByRole('radio', { name: 'Quarterly' }))
    expect(screen.getAllByText('*').length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('radio', { name: 'Common size' }))
    expect(screen.getByText(/common size/)).toBeTruthy()
  })
  it('links each value to its EDGAR filing when asked, with the XBRL tag in the tooltip', async () => {
    const { FinancialsTab } = await import('./components/Financials')
    render(<QueryClientProvider client={new QueryClient()}><FinancialsTab ticker="AAPL" /></QueryClientProvider>)
    await screen.findByRole('table', { name: 'Financial statements' })
    expect(screen.queryAllByRole('link', { name: /Opens the filing on EDGAR/ })).toHaveLength(0)
    fireEvent.click(screen.getByRole('switch', { name: 'Link to filings' }))
    const links = screen.getAllByRole('link', { name: /Opens the filing on EDGAR/ })
    expect(links.length).toBeGreaterThan(10)
    const rev = links.find((a) => /Revenue FY2026/.test(a.getAttribute('aria-label') ?? ''))
    expect(rev?.getAttribute('href')).toMatch(/^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/320193\//)
    expect(rev?.getAttribute('aria-label')).toMatch(/XBRL RevenueFromContractWithCustomerExcludingAssessedTax, 10-K filed/)
  })
})

describe('median and growthSeries', () => {
  it('median ignores gaps and averages the middle pair', () => {
    expect(median([3, null, 1, 2])).toBe(2)
    expect(median([4, 1, 2, 3])).toBe(2.5)
    expect(median([null])).toBeNull()
  })
  it('growth is YoY percent vs the prior fiscal year; TTM and a zero base are gaps', () => {
    const cols = [col('FY2023', 'FY', 2023, null, {}), col('FY2024', 'FY', 2024, null, {}), col('FY2025', 'FY', 2025, null, {}), col('TTM', 'TTM', 2025, null, {})]
    expect(growthSeries(cols, [100, 110, -55, 90])).toEqual([null, 10, -150, null])
    expect(growthSeries(cols, [0, 5, null, 1])).toEqual([null, null, null, null])
  })
})

describe('source text', () => {
  it('names the tag, form, date and accession, and how a computed value was made', () => {
    expect(sourceText({ tag: 'Revenues', accn: '0001-26-1', form: '10-K', filed: '2026-11-03', derived: false, note: null, url: null }))
      .toBe('XBRL Revenues, 10-K filed 2026-11-03, accession 0001-26-1')
    expect(sourceText({ tag: 'Revenues', accn: '', form: '10-Q', filed: null, derived: true, note: 'sum of the last four quarters', url: null }))
      .toBe('XBRL Revenues, 10-Q; computed: sum of the last four quarters')
  })
})
