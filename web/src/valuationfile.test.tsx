import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Assumptions, ImportedValuation, ValuationFile } from './api/types'
import company from './fixtures/company.json'

const base = company.default_assumptions.base as Assumptions
const file = (over: Partial<ValuationFile> = {}): ValuationFile => ({
  format: 'mosa.valuation/1', ticker: 'AAPL', created_at: '2026-11-01T10:00:00+00:00', model: 'dcf', assumptions: base, montecarlo: null,
  data: { version: 'n15:FY2025:2026-11-01', price: 150, price_as_of: '2026-11-01' }, result: { value_per_share: 180, margin_of_safety: 1 / 6 },
  producer: { app: 'mosa', engine_version: 'dev', assumptions_version: 1 }, note: 'thesis: services margin', ...over,
})

const imported: ValuationFile[] = []
let nextImport: (f: ValuationFile) => ImportedValuation = (f) => ({ file: f, value_now: 180, price_now: 160, price_as_of_now: '2026-11-21',
  data_version_now: f.data.version, margin_of_safety_now: 1 - 160 / 180, data_changed: false, engine_changed: false })
vi.mock('./api/client', async (orig) => ({
  ...(await orig<typeof import('./api/client')>()),
  importValuationFile: async (f: ValuationFile) => { imported.push(f); return nextImport(f) },
  exportExcel: async (t: string) => { excel.push(t); return { name: `${t}-2026-11-21-dcf.xlsx`, blob: new Blob(['x']) } },
}))
const excel: string[] = []
const downloads: string[] = []
vi.mock('./download', async (orig) => ({ ...(await orig<typeof import('./download')>()), download: (name: string) => { downloads.push(name) } }))
vi.mock('./lib/notify', () => ({ notify: async () => undefined }))
const { readValuationFile } = await import('./api/client')
const { ValuationFileCard } = await import('./components/ValuationFile')
const { fileName } = await import('./download')

afterEach(() => { cleanup(); imported.length = 0 })

describe('readValuationFile', () => {
  it('accepts a valid file', () => {
    const r = readValuationFile(JSON.stringify(file()))
    expect('file' in r && r.file.ticker).toBe('AAPL')
  })
  it('explains what is wrong in words', () => {
    expect(readValuationFile('{oops')).toEqual({ error: expect.stringMatching(/not JSON/) })
    expect(readValuationFile('{"a":1}')).toEqual({ error: expect.stringMatching(/not a Mosa valuation file/) })
    expect(readValuationFile(JSON.stringify(file({ format: 'mosa.valuation/2' as 'mosa.valuation/1' })))).toEqual({ error: expect.stringMatching(/mosa.valuation\/2.*can't read/) })
    const broken = { ...file(), assumptions: { ...base, wacc_override: 'high' } }
    expect(readValuationFile(JSON.stringify(broken))).toEqual({ error: expect.stringMatching(/assumptions/) })
  })
  it('names files by ticker and date', () => expect(fileName(file())).toBe('AAPL-2026-11-01.mosa.json'))
})

const renderCard = (onLoad = vi.fn()) => {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ValuationFileCard ticker="AAPL" model="fcff" assumptions={base} onLoad={onLoad} />
      </QueryClientProvider>
    </MemoryRouter>,
  )
  return onLoad
}
const choose = (text: string) => {
  const input = screen.getByLabelText('Import a .mosa.json valuation file') as HTMLInputElement
  fireEvent.change(input, { target: { files: [new File([text], 'x.mosa.json', { type: 'application/json' })] } })
}

describe('valuation file card', () => {
  it('imports a file, reports a reproduced value, and loads its inputs on request', async () => {
    const onLoad = renderCard()
    choose(JSON.stringify(file()))
    expect(await screen.findByText(/reproduces exactly/)).toBeTruthy()
    expect(imported).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Use these inputs' }))
    expect(onLoad).toHaveBeenCalledWith(base)
  })

  it('shows old vs new value when the data changed', async () => {
    nextImport = (f) => ({ file: f, value_now: 190, price_now: 160, price_as_of_now: '2026-11-21', data_version_now: 'n15:FY2026:2026-11-21',
      margin_of_safety_now: null, data_changed: true, engine_changed: true })
    renderCard()
    choose(JSON.stringify(file()))
    expect(await screen.findByText(/data changed since the file was written/)).toBeTruthy()
    expect(screen.getByText('$190.00')).toBeTruthy()
    expect(screen.getByText(/different Mosa version/)).toBeTruthy()
  })

  it('downloads the Excel workbook under the server-given name', async () => {
    renderCard()
    fireEvent.click(screen.getByRole('button', { name: 'Export to Excel' }))
    await vi.waitFor(() => expect(downloads).toContain('AAPL-2026-11-21-dcf.xlsx'))
    expect(excel).toEqual(['AAPL'])
  })

  it('refuses another ticker or a broken file without calling the server', async () => {
    renderCard()
    choose(JSON.stringify(file({ ticker: 'MSFT' })))
    expect(await screen.findByRole('link', { name: 'Open MSFT' })).toBeTruthy()
    choose('not json')
    expect(await screen.findByText(/not JSON/)).toBeTruthy()
    expect(imported).toHaveLength(0)
  })
})
