import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { outOfBounds } from './bounds'
import { SliderField } from './components/SliderField'

afterEach(cleanup)

describe('out-of-bounds slider values (#168)', () => {
  it('flags values outside the bounds, with a tolerance at the edges', () => {
    expect(outOfBounds(0.05, [0, 0.04])).toBe(true)
    expect(outOfBounds(-0.01, [0, 0.04])).toBe(true)
    expect(outOfBounds(0.04, [0, 0.04])).toBe(false)
    expect(outOfBounds(0.04 + 1e-12, [0, 0.04])).toBe(false)
  })

  it('shows the problem and clamps in one click', () => {
    const onChange = vi.fn()
    render(<SliderField id="g" label="Terminal growth" unit="pct" step={0.0025} min={0} max={0.035} value={0.04} def={0.03} onChange={onChange} onReset={() => {}} />)
    expect(screen.getByText(/Outside the allowed range/)).toBeTruthy()
    expect(screen.getByLabelText('Terminal growth slider').getAttribute('aria-invalid')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: /Clamp to/ }))
    expect(onChange).toHaveBeenCalledWith(0.035)
  })

  it('stays quiet inside the bounds', () => {
    render(<SliderField id="g" label="Terminal growth" unit="pct" step={0.0025} min={0} max={0.035} value={0.03} def={0.03} onChange={() => {}} onReset={() => {}} />)
    expect(screen.queryByText(/Outside the allowed range/)).toBeNull()
  })
})
