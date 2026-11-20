import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import fixture from './fixtures/company.json'
import type { CompanyReady } from './api/types'
import { bounds, clamp } from './bounds'
import { useDebouncedValue } from './hooks'
import { useAssumptions } from './store'

const co = fixture as unknown as CompanyReady

describe('useDebouncedValue', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())
  it('emits once per burst, after the delay, with the last value', () => {
    const { result, rerender } = renderHook(({ v }) => useDebouncedValue(v, 150), { initialProps: { v: 0 } })
    const seen = new Set<number>([result.current])
    for (let i = 1; i <= 10; i++) {
      rerender({ v: i })
      act(() => { vi.advanceTimersByTime(50) })
      seen.add(result.current)
    }
    expect(result.current).toBe(0) // never settled during the burst
    act(() => { vi.advanceTimersByTime(150) })
    expect(result.current).toBe(10)
    expect([...seen]).toEqual([0])
  })
})

describe('store', () => {
  beforeEach(() => useAssumptions.getState().init('AAPL', co.default_assumptions))
  it('switches scenarios and goes custom on edit', () => {
    const s = () => useAssumptions.getState()
    s().applyScenario('bull')
    expect(s().scenario).toBe('bull')
    expect(s().assumptions!.revenue_growth_y1).toBe(co.default_assumptions.bull.revenue_growth_y1)
    s().set('tax_rate', 0.2)
    expect(s().scenario).toBe('custom')
    s().resetField('tax_rate') // reset to last chosen scenario's default
    expect(s().assumptions!.tax_rate).toBe(co.default_assumptions.bull.tax_rate)
    s().reset()
    expect(s().scenario).toBe('base')
  })
  it('keeps converge years <= horizon', () => {
    useAssumptions.getState().set('horizon_years', 5)
    expect(useAssumptions.getState().assumptions!.margin_converge_years).toBeLessThanOrEqual(5)
  })
})

describe('slider bounds', () => {
  const a = co.default_assumptions.base
  it('uses API limits', () => expect(bounds('revenue_growth_y1', co.limits, a)).toEqual([-0.3, 0.6]))
  it('caps terminal growth by rf and wacc spread', () => {
    const [, hi] = bounds('terminal_growth', co.limits, { ...a, risk_free: 0.03 })
    expect(hi).toBe(0.03)
    const [, hi2] = bounds('terminal_growth', co.limits, { ...a, wacc_override: 0.04, risk_free: 0.05 })
    expect(hi2).toBeCloseTo(0.035)
  })
  it('caps converge years by horizon and clamps', () => {
    expect(bounds('margin_converge_years', co.limits, { ...a, horizon_years: 6 })[1]).toBe(6)
    expect(clamp(9, [0, 1])).toBe(1)
  })
})
