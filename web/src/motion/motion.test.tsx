import { act, cleanup, render, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AnimatedNumber } from './AnimatedNumber'
import { movedMeaningfully } from './Flash'
import { fmtIntl } from './format'
import { atRest, step } from './spring'
import { SPRING } from './tokens'
import { useSpring } from './useSpring'

const mockReduce = (reduce: boolean) =>
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: reduce && q.includes('reduce'), media: q, addEventListener() {}, removeEventListener() {} }))

beforeEach(() => { vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'] }); mockReduce(false) })
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals() })

const frames = (n: number) => act(() => { vi.advanceTimersByTime(n * 16) })

describe('spring physics', () => {
  it('converges to the target without overshoot when critically damped', () => {
    let s = { x: 0, v: 0 }
    let max = 0
    for (let i = 0; i < 240; i++) { for (let j = 0; j < 4; j++) s = step(s, 10, SPRING.settle, 1 / 240); max = Math.max(max, s.x) }
    expect(max).toBeLessThanOrEqual(10.001)
    expect(atRest(s, 10, 0.005)).toBe(true)
  })
})

describe('useSpring', () => {
  it('starts at the target and glides to a new one', () => {
    const { result, rerender } = renderHook(({ v }) => useSpring(v, SPRING.settle), { initialProps: { v: 100 } })
    expect(result.current).toBe(100)
    rerender({ v: 200 })
    frames(3)
    expect(result.current).toBeGreaterThan(100)
    expect(result.current).toBeLessThan(200)
    frames(120)
    expect(result.current).toBe(200)
  })

  it('jumps straight to the value under prefers-reduced-motion', () => {
    mockReduce(true)
    const { result, rerender } = renderHook(({ v }) => useSpring(v), { initialProps: { v: 100 } })
    rerender({ v: 200 })
    expect(result.current).toBe(200) // synchronously, no frames needed
  })

  it('is interrupt-safe: re-targets mid-flight from the current value, not from either end', () => {
    const { result, rerender } = renderHook(({ v }) => useSpring(v, SPRING.settle), { initialProps: { v: 0 } })
    rerender({ v: 100 })
    frames(8)
    const mid = result.current!
    expect(mid).toBeGreaterThan(0)
    expect(mid).toBeLessThan(100)
    rerender({ v: 0 }) // user reverses
    expect(result.current).toBe(mid) // no snap on the render of the new target
    frames(1)
    expect(Math.abs(result.current! - mid)).toBeLessThan(40) // continuous
    frames(200)
    expect(result.current).toBe(0)
  })

  it('passes null through', () => {
    const { result } = renderHook(() => useSpring(null))
    expect(result.current).toBeNull()
  })
})

describe('AnimatedNumber', () => {
  it('formats with the given formatter, tabular figures, and hides in-flight text from screen readers', () => {
    const { container, rerender } = render(<AnimatedNumber value={10} format={(n) => `$${n.toFixed(2)}`} />)
    const el = () => container.firstElementChild as HTMLElement
    expect(el().textContent).toBe('$10.00')
    expect(el().className).toContain('tabular-nums')
    expect(el().getAttribute('aria-hidden')).toBeNull()
    rerender(<AnimatedNumber value={20} format={(n) => `$${n.toFixed(2)}`} />)
    frames(3)
    expect(el().getAttribute('aria-hidden')).toBe('true')
    frames(120)
    expect(el().textContent).toBe('$20.00')
    expect(el().getAttribute('aria-hidden')).toBeNull()
  })
  it('shows a dash for missing values', () => {
    const { container } = render(<AnimatedNumber value={null} />)
    expect(container.textContent).toBe('–')
  })
})

describe('fmtIntl', () => {
  it('groups thousands, uses a true minus and never prints -0', () => {
    expect(fmtIntl(1234567.891, { maximumFractionDigits: 1 })).toBe('1,234,567.9')
    expect(fmtIntl(-12.5, { maximumFractionDigits: 1 })).toBe('−12.5')
    expect(fmtIntl(-0.001, { maximumFractionDigits: 2 })).toBe('0')
    expect(fmtIntl(0.1234, { style: 'percent', maximumFractionDigits: 1 })).toBe('12.3%')
  })
})

describe('Flash threshold', () => {
  it('ignores the first value and small moves, fires on a meaningful one', () => {
    expect(movedMeaningfully(null, 100, 0.05)).toBe(false)
    expect(movedMeaningfully(100, 103, 0.05)).toBe(false)
    expect(movedMeaningfully(100, 94, 0.05)).toBe(true)
    expect(movedMeaningfully(100, undefined, 0.05)).toBe(false)
  })
})
