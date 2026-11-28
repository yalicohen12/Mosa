import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { FirstVisitNotice, InlineDisclaimer } from './components/Disclaimer'
import { Footer } from './components/Shell'
import { NOTICE_KEY } from './legal/disclaimer'
import MethodologyPage from './pages/MethodologyPage'

const inRouter = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>)
beforeEach(() => localStorage.clear())
afterEach(cleanup)

describe('disclaimer', () => {
  it('footer carries the not-advice copy and links to the methodology page', () => {
    inRouter(<Footer />)
    expect(screen.getByText(/Nothing here is investment advice/)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Methodology' }).getAttribute('href')).toBe('/methodology')
  })

  it('footer credits every data source and the Yahoo personal-use limit (docs/data/licensing.md)', () => {
    inRouter(<Footer />)
    const text = document.querySelector('footer')?.textContent ?? ''
    for (const s of ['SEC EDGAR', 'Federal Reserve', 'FRED', 'Yahoo Finance', 'personal use', 'Damodaran']) expect(text).toContain(s)
  })

  it('first-visit notice shows once and stays dismissed', () => {
    inRouter(<FirstVisitNotice />)
    fireEvent.click(screen.getByRole('button', { name: 'I understand' }))
    expect(screen.queryByRole('region', { name: 'Disclaimer' })).toBeNull()
    expect(localStorage.getItem(NOTICE_KEY)).toBe('1')
    cleanup()
    inRouter(<FirstVisitNotice />)
    expect(screen.queryByRole('region', { name: 'Disclaimer' })).toBeNull()
  })

  it('first-visit notice reserves its height while open and releases it when dismissed', () => {
    const root = document.documentElement
    inRouter(<FirstVisitNotice />)
    expect(root.style.getPropertyValue('--notice-h')).toMatch(/^\d+px$/)
    fireEvent.click(screen.getByRole('button', { name: 'I understand' }))
    expect(root.style.getPropertyValue('--notice-h')).toBe('0px')
  })

  it('inline reminder links to the methodology', () => {
    inRouter(<InlineDisclaimer />)
    expect(screen.getByRole('link', { name: 'How this is calculated' })).toBeTruthy()
  })

  it('methodology page renders its sections', () => {
    inRouter(<MethodologyPage />)
    expect(screen.getByRole('heading', { level: 1, name: 'How Mosa calculates value' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Monte Carlo' })).toBeTruthy()
  })

  it('no buy/sell recommendation labels in UI source', () => {
    // Advisers Act posture (plan 03 7.1): outputs are valuations under the user's assumptions, never trade calls.
    const src = import.meta.glob<string>(['./**/*.tsx', '!./**/*.test.tsx'], { query: '?raw', import: 'default', eager: true })
    expect(Object.keys(src).length).toBeGreaterThan(20)
    const hits = Object.entries(src).filter(([, code]) => />\s*(Strong )?(Buy|Sell)\s*</.test(code)).map(([f]) => f)
    expect(hits).toEqual([])
  })
})
