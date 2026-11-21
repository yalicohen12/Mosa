import { act, cleanup, render, renderHook, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from './api/client'
import { announce, useAnnounce, useAnnouncer } from './announce'
import { Announcer } from './components/Announcer'
import { ComputeErrorAlert } from './components/ErrorAlert'
import { SliderField } from './components/SliderField'
import { mcDoneText } from './mc'

beforeEach(() => { vi.useFakeTimers(); useAnnouncer.setState({ polite: '', assertive: '', seq: 0 }) })
afterEach(() => { cleanup(); vi.useRealTimers() })
const flush = (ms = 0) => act(() => { vi.advanceTimersByTime(ms + 20) })

describe('Announcer (#80)', () => {
  it('has one polite and one assertive region, present before any message', () => {
    render(<Announcer />)
    expect(screen.getByTestId('announce-polite').getAttribute('aria-live')).toBe('polite')
    expect(screen.getByTestId('announce-assertive').getAttribute('aria-live')).toBe('assertive')
    act(() => announce('Done'))
    flush()
    expect(screen.getByTestId('announce-polite').textContent).toBe('Done')
  })

  it('reads a settling value once, after it stops changing', () => {
    const spy = vi.fn()
    const unsub = useAnnouncer.subscribe((s) => { if (s.polite) spy(s.polite) })
    const { rerender } = renderHook(({ m }) => useAnnounce(m), { initialProps: { m: null as string | null } })
    for (const v of ['$100', '$101', '$102', '$103']) { rerender({ m: v }); flush(100) } // a held arrow key: values every 100 ms
    expect(spy).not.toHaveBeenCalled()
    flush(800)
    expect(spy.mock.calls).toEqual([['$103']])
    rerender({ m: '$103' }); flush(900) // same text again: not repeated
    expect(spy).toHaveBeenCalledTimes(1)
    unsub()
  })

  it('a rejected input is announced exactly once, however long the drag stays invalid', () => {
    const spy = vi.fn()
    const unsub = useAnnouncer.subscribe((s) => { if (s.assertive) spy(s.assertive) })
    const err = () => new ApiError(422, [{ loc: ['body', 'assumptions', 'wacc_override'], msg: 'too low' }], { code: 'validation_error' })
    const { rerender, container } = render(<ComputeErrorAlert error={err()} hasLast={true} />)
    for (let i = 0; i < 5; i++) { rerender(<ComputeErrorAlert error={err()} hasLast={true} />); flush(100) }
    flush(400)
    expect(spy).toHaveBeenCalledTimes(1)
    expect(container.querySelector('[role="alert"]')).toBeNull() // the box itself is not a second live region
    unsub()
  })

  it('a request failure stays an alert box', () => {
    const { container } = render(<ComputeErrorAlert error={new ApiError(503, 'down', { code: 'upstream_unavailable', retryable: true })} hasLast={false} />)
    expect(container.querySelector('[role="alert"]')).not.toBeNull()
  })

  it('field errors are linked text, not live regions', () => {
    render(<SliderField id="wacc" label="WACC" value={0.1} def={0.1} min={0} max={1} step={0.01} unit="pct" error="must exceed growth" onChange={() => {}} onReset={() => {}} />)
    const input = screen.getByLabelText('WACC')
    expect(input.getAttribute('aria-invalid')).toBe('true')
    const msg = document.getElementById(input.getAttribute('aria-describedby') ?? '')
    expect(msg?.textContent).toBe('must exceed growth')
    expect(msg?.getAttribute('role')).toBeNull()
  })

  it('Monte Carlo completion text', () => {
    expect(mcDoneText(123.4, 0.62, 10000)).toBe('Simulation complete, 10,000 draws: median value $123.40, 62% chance the value is above the price.')
    expect(mcDoneText(5, null, 2000)).toBe('Simulation complete, 2,000 draws: median value $5.00.')
  })
})
