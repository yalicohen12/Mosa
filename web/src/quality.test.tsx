import { cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, describe, expect, it } from 'vitest'
import type { QualityReport, QualityScore } from './api/types'
import fixture from './fixtures/quality.json'
import { QualityTab } from './components/Quality'
import { scoreText } from './quality'

afterEach(cleanup)

describe('quality scores (#105)', () => {
  const r = fixture as unknown as QualityReport

  it('fixture carries all three scores with every component', () => {
    expect(r.beneish.components).toHaveLength(8)
    expect(r.piotroski.components).toHaveLength(9)
    expect(r.altman.score).not.toBeNull()
  })

  it('says "not computed" instead of a zero when an input is missing', () => {
    const missing: QualityScore = { ...r.altman, score: null, zone: null, missing: ['retained_earnings'] }
    expect(scoreText(missing)).toBe('not computed')
    expect(scoreText({ ...r.piotroski, score: 6, out_of: 8 })).toBe('6 of 8')
  })

  it('renders zones as text, not colour only', () => {
    const qc = new QueryClient()
    qc.setQueryData(['quality', 'AAPL'], r)
    render(<QueryClientProvider client={qc}><QualityTab ticker="AAPL" /></QueryClientProvider>)
    expect(screen.getByText('Safe zone')).toBeTruthy()
    expect(screen.getByText('Unlikely manipulator')).toBeTruthy()
    expect(screen.getByRole('heading', { name: /Piotroski/ })).toBeTruthy()
  })
})
