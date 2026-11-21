import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeAll, describe, expect, it } from 'vitest'
import type { CompanyReady } from './api/types'
import fixture from './fixtures/company.json'
import { Workspace, type Pieces } from './pages/Workspace'
import { buildVM, fcffDrivers } from './summary'

const co = fixture as unknown as CompanyReady
const vm = buildVM(co, 'base', { value: co.scenario_values.base, reverse: null }, fcffDrivers(co.default_assumptions.base, 0.096, co.default_provenance))
const box = (t: string) => <div>{t}</div>
const pieces = (over: Partial<Pieces> = {}): Pieces => ({
  ticker: co.ticker, tab: 'summary', vm, model: 'fcff', live: null,
  panel: <label>Growth <input aria-label="Revenue growth" /></label>, heroControls: box('scenario chips'), banner: box('reliability banner'), caveats: box('data notes'),
  freshness: box('freshness'), toolbar: box('toolbar'), story: box('implied story'), chart: box('price chart'), alerts: null, valuation: box('value bridge'),
  reverse: box('reverse dcf'), forecast: box('forecast table'), heatmap: box('sensitivity heatmap'), earnings: box('earnings power'), snapshots: box('saved scenarios'),
  resultsCol: (c: ReactNode) => <div>{c}</div>, heavyView: box('mc or relative view'), ...over,
})
const wrap = (p: Pieces) => render(<MemoryRouter><Workspace {...p} /></MemoryRouter>)

afterEach(cleanup)
beforeAll(() => { globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } })

describe('Valuation view layers', () => {
  it('first screen: verdict, sentence, chart and drivers; the working is behind sub-tabs, one at a time', () => {
    wrap(pieces())
    expect(screen.getAllByText('Overvalued').length).toBeGreaterThan(0)
    expect(screen.getByText('price chart')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'What drives this' })).toBeTruthy()
    // the default sub-tab is Value; the others are not rendered until chosen
    expect(screen.getByText('value bridge')).toBeTruthy()
    for (const hidden of ['sensitivity heatmap', 'earnings power', 'saved scenarios']) expect(screen.queryByText(hidden)).toBeNull()
    fireEvent.mouseDown(screen.getByRole('tab', { name: 'Risk and odds' }), { button: 0 })
    expect(screen.getByText('sensitivity heatmap')).toBeTruthy()
    expect(screen.queryByText('value bridge')).toBeNull()
  })
  it('data notes sit behind a disclosure; the reliability banner stays on the first screen', () => {
    wrap(pieces())
    expect(screen.getByText('reliability banner')).toBeTruthy()
    expect(screen.getByText('data notes').closest('details')?.open).toBe(false)
  })
  it('assumptions open in a drawer from one button', () => {
    wrap(pieces())
    expect(screen.queryByLabelText('Revenue growth')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /Adjust assumptions/ }))
    expect(screen.getByLabelText('Revenue growth')).toBeTruthy()
  })
  it('other views show their own content without the valuation layers', () => {
    wrap(pieces({ tab: 'mc' }))
    expect(screen.getByText('mc or relative view')).toBeTruthy()
    expect(screen.queryByText('price chart')).toBeNull()
  })
})
