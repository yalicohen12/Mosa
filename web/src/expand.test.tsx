import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it } from 'vitest'
import { ChartFrame } from './components/ChartFrame'

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
  window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia
})
afterEach(cleanup)

const frame = (status: 'ready' | 'empty' = 'ready', withOption = true) =>
  render(<ChartFrame chartRef={() => {}} title="P/E" aria="P/E chart" height={100} status={status} option={withOption ? { series: [] } : undefined} />)

describe('chart expand', () => {
  it('opens a labelled dialog with the chart and closes on Escape', () => {
    frame()
    fireEvent.click(screen.getByRole('button', { name: 'Expand chart: P/E' }))
    const d = screen.getByRole('dialog', { name: 'P/E' })
    expect(d.textContent).toContain('P/E chart')
    expect(screen.getByRole('button', { name: 'Close expanded chart' })).toBeTruthy()
    fireEvent.keyDown(d, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
  })
  it('no button without an option or when the chart has nothing to show', () => {
    frame('ready', false)
    expect(screen.queryByRole('button', { name: /Expand/ })).toBeNull()
    cleanup()
    frame('empty')
    expect(screen.queryByRole('button', { name: /Expand/ })).toBeNull()
  })
})
