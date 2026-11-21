import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import company from './fixtures/company.json'
import companyRi from './fixtures/company-ri.json'
import type { CompanyReady, CompanyRI } from './api/types'
import { useUrlSync } from './hooks'
import { checkFcffUrl, checkRiUrl, checkWeight, droppedNotice } from './urlCheck'
import { buildSearch, parseSearch, type Origin } from './urlstate'

afterEach(cleanup)
const co = company as unknown as CompanyReady
const ri = companyRi as unknown as CompanyRI
const check = (search: string) => checkFcffUrl(parseSearch(search), co.default_assumptions, co.limits)

describe('shared links are validated (#97)', () => {
  it('keeps in-range values', () => {
    const c = check('?s=bull&a=tax_rate:0.2;beta:1.3')
    expect(c.dropped).toEqual([])
    expect(c.url).toEqual({ origin: 'bull', diff: 'tax_rate:0.2;beta:1.3' })
  })
  it('drops out-of-range values back to the scenario default and names them', () => {
    const c = check('?a=tax_rate:0.9;beta:1.3;horizon_years:40')
    expect(c.dropped).toEqual(['horizon years', 'tax rate'])
    expect(c.url?.diff).toBe('beta:1.3')
  })
  it('checks every year of a custom growth path', () => {
    const path = Array(10).fill(0.05).map((g, i) => (i === 3 ? 4 : g)).join('_')
    expect(check(`?a=growth_path:${path}`).dropped).toEqual(['growth path'])
  })
  it('enforces the horizon invariants the server requires', () => {
    const c = check('?a=horizon_years:6;growth_path:0.1_0.09_0.08_0.07_0.06_0.05_0.04_0.03_0.03_0.03')
    const a = new URLSearchParams(`a=${c.url?.diff}`).get('a') ?? ''
    expect(a).toBe('horizon_years:6;growth_path:0.1_0.09_0.08_0.07_0.06_0.05') // path cut to the horizon
    const b = check('?a=horizon_years:6;margin_converge_years:9') // converge years above the horizon are out of bounds
    expect(b.url?.diff).toBe('horizon_years:6')
    expect(b.dropped).toEqual(['margin converge years'])
  })
  it('a link with only bad values still wins over a local draft (as plain Base)', () => {
    expect(check('?a=beta:99').url).toEqual({ origin: 'base', diff: '' })
  })
  it('validates residual-income links against the RI bounds', () => {
    const c = checkRiUrl(parseSearch('?a=payout:2;roe_end:0.2'), ri.default_assumptions)
    expect(c.dropped).toEqual(['payout'])
    expect(c.url?.diff).toBe('roe_end:0.2')
  })
  it('reads the Relative weight from w= and rejects nonsense', () => {
    expect(checkWeight('?w=0.7')).toEqual({ w: 0.7, dropped: [] })
    expect(checkWeight('?w=2')).toEqual({ w: null, dropped: ['relative weight'] })
    expect(checkWeight('')).toEqual({ w: null, dropped: [] })
    expect(buildSearch('base', { x: 1 }, { x: 1 }, 0.7)).toBe('?w=0.7')
  })
  it('words the notice', () => {
    expect(droppedNotice(['tax rate', 'beta'])).toBe('This link had out-of-range values for tax rate, beta; they were reset to the defaults.')
  })
})

describe('history (#97)', () => {
  const base = { a: 1 }
  function Harness({ onPop }: { onPop: (s: string) => void }) {
    const [origin, setOrigin] = useState<Origin>('base')
    const [a, setA] = useState({ a: 1 })
    useUrlSync(origin, a, origin === 'base' ? base : { a: 2 }, { onPop })
    const nav = useNavigate()
    return (
      <>
        <button onClick={() => { setOrigin('bull'); setA({ a: 2 }) }}>bull</button>
        <button onClick={() => setA({ a: 5 })}>edit</button>
        <button onClick={() => nav(-1)}>back</button>
        <div data-testid="where">{useLocation().search}</div>
      </>
    )
  }
  it('a scenario apply pushes (Back undoes it), edits replace, and Back hands the old URL to onPop', async () => {
    const onPop = vi.fn()
    render(<MemoryRouter initialEntries={['/c/AAPL/dcf']}><Harness onPop={onPop} /></MemoryRouter>)
    act(() => screen.getByRole('button', { name: 'bull' }).click())
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe('?s=bull'))
    act(() => screen.getByRole('button', { name: 'back' }).click())
    await waitFor(() => expect(screen.getByTestId('where').textContent).toBe(''))
    expect(onPop).toHaveBeenCalledWith('')
  })
})
