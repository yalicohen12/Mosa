import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import type { CompanyReady } from './api/types'
import { CompanyHeaderView } from './components/Header'
import fixture from './fixtures/company.json'
import { valueName, valueRange, valueWho } from './mosaValue'
import { buildVM } from './summary'

afterEach(cleanup)
const co = fixture as unknown as CompanyReady

describe('canonical Mosa value (#11)', () => {
  it('names the headline by scenario and never calls a scenario chip "Mosa value"', () => {
    expect(valueName('base')).toBe('Mosa value')
    expect(valueName('custom')).toBe('Your value')
    expect(valueName('bear')).toBe('Bear-case value')
    expect(valueWho('base')).toBe("Mosa's value")
  })
  it('range is bear to bull, widened to include the value', () => {
    expect(valueRange({ bear: 80, bull: 160 }, 120)).toEqual({ low: 80, high: 160 })
    expect(valueRange({ bear: 80, bull: 160 }, 200)).toEqual({ low: 80, high: 200 })
    expect(valueRange({ bear: 80, bull: 160 }, null)).toEqual({ low: 80, high: 160 })
  })
  it('Summary and header show the same number under the same name', () => {
    const live = 151.23
    const vm = buildVM(co, 'base', { value: live }, [])
    expect(vm.valueName).toBe('Mosa value')
    expect(vm.value).toBe(live)
    const store = { scenario: 'base' as const, origin: 'base' as const, prev: null, undo: () => {}, reset: () => {}, applyScenario: () => {} }
    render(<MemoryRouter><CompanyHeaderView company={co} notes={[]} model="fcff" value={live} upside={0.1} mos={0.1} store={store} /></MemoryRouter>)
    expect(screen.getAllByText(/Mosa value/).length).toBe(1)
    expect(screen.queryByText(/Blended/)).toBeNull()
  })
})
