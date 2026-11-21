import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { SensitivityGrid } from './api/types'
import { contrast, mixHex, onColor } from './charts/kit'
import { heatFill, heatmapOption } from './charts/options'
import { ChartFrame } from './components/ChartFrame'
import type { ChartTheme } from './theme'

afterEach(cleanup)

const LIGHT: ChartTheme = { text: '#16191c', muted: '#61676e', border: '#e2e0d8', surface: '#ffffff', accent: '#0f6b5c', under: '#1c5fb8', over: '#b4470c', warn: '#8a5a00', 'chart-line': '#3b4a5a', 'heat-under': '#a9c3e8', 'heat-over': '#f2be9c' }
const DARK: ChartTheme = { text: '#e8eaec', muted: '#959da5', border: '#2c3238', surface: '#181c20', accent: '#4fc3ad', under: '#6ea8ff', over: '#ff9b5e', warn: '#f0b44c', 'chart-line': '#9fb3c8', 'heat-under': '#2c4466', 'heat-over': '#6b3f25' }

describe('contrast helpers (#78)', () => {
  it('measures WCAG contrast', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 0)
    expect(contrast('#fff', '#fff')).toBeCloseTo(1, 5)
    expect(contrast('var(--x)', '#fff')).toBe(1)
  })
  it('mixes like a colour ramp', () => {
    expect(mixHex('#000000', '#ffffff', 0.5)).toBe('#808080')
    expect(mixHex('#102030', '#102030', 0.3)).toBe('#102030')
  })
  it('keeps the preferred colour when it is legible, otherwise picks black or white', () => {
    expect(onColor('#ffffff', '#16191c')).toBe('#16191c')
    expect(onColor('#1a1a1a', '#16191c')).toBe('#ffffff')
    expect(onColor('#f5f5f5', '#e8eaec')).toBe('#000000')
  })
  it('every heatmap label reaches 4.5:1 on its own cell, light and dark', () => {
    const ups = [-0.8, -0.5, -0.25, 0, 0.25, 0.5, 0.8]
    const grid: SensitivityGrid = { x: { param: 'wacc', values: ups.map((_, i) => i) }, y: { param: 'terminal_growth', values: [0] }, values: [ups.map(() => 100)], upside: [ups], price: 100, base_cell: [0, 0] }
    for (const t of [LIGHT, DARK]) {
      const o = heatmapOption({ t, grid, values: grid.values, upside: grid.upside, compact: false }) as { series: { data: { value: number[]; label?: { color: string } }[] }[] }
      for (const d of o.series[0].data) expect(contrast(heatFill(t, d.value[3]), d.label!.color)).toBeGreaterThanOrEqual(4.5)
    }
  })
})

describe('chart summary and table (#60)', () => {
  it('shows the takeaway sentence and a table with the data when ready', () => {
    render(<ChartFrame chartRef={() => {}} title="Histogram" aria="h" height={100} summary="Median $100." table={{ caption: 'Bins', head: ['Bin', 'Draws'], rows: [['$0 – $10', '5'], ['$10 – $20', '7']] }} />)
    expect(screen.getByText('Median $100.')).toBeTruthy()
    fireEvent.click(screen.getByText('View as table'))
    const table = screen.getByRole('table', { name: 'Bins' })
    expect(table.querySelectorAll('tbody tr')).toHaveLength(2)
    expect(screen.getByRole('rowheader', { name: '$10 – $20' })).toBeTruthy()
  })
  it('hides both while the chart is loading or empty', () => {
    render(<ChartFrame chartRef={() => {}} title="T" aria="a" height={100} status="loading" summary="S" table={{ caption: 'C', head: ['a'], rows: [['1']] }} />)
    expect(screen.queryByText('S')).toBeNull()
    expect(screen.queryByText('View as table')).toBeNull()
  })
})
