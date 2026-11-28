import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { IntInput } from './components/IntInput'
import { parseIntDraft } from './intDraft'

afterEach(cleanup)

describe('integer draft inputs (MC draws and seed)', () => {
  it('parses and clamps on commit, rejects junk', () => {
    expect(parseIntDraft('2000', 500, 50000)).toBe(2000)
    expect(parseIntDraft(' 12.6 ', 500, 50000)).toBe(500)
    expect(parseIntDraft('999999', 500, 50000)).toBe(50000)
    expect(parseIntDraft('-5', 0, 10)).toBe(0)
    expect(parseIntDraft('', 0, 10)).toBeNull()
    expect(parseIntDraft('-', 0, 10)).toBeNull()
    expect(parseIntDraft('abc', 0, 10)).toBeNull()
  })
  it('typing 2000 commits 2000 once, on Enter; an invalid draft reverts on blur', () => {
    const onCommit = vi.fn()
    render(<IntInput label="Draws" min={500} max={50000} value={10000} onCommit={onCommit} />)
    const el = screen.getByRole('textbox', { name: 'Draws' }) as HTMLInputElement
    for (const v of ['2', '20', '200', '2000']) fireEvent.change(el, { target: { value: v } })
    expect(onCommit).not.toHaveBeenCalled()
    expect(el.value).toBe('2000')
    fireEvent.keyDown(el, { key: 'Enter' })
    expect(onCommit).toHaveBeenCalledWith(2000)
    expect(onCommit).toHaveBeenCalledTimes(1)
    fireEvent.change(el, { target: { value: 'x' } })
    fireEvent.blur(el)
    expect(onCommit).toHaveBeenCalledTimes(1)
    expect(el.value).toBe('10000')
  })
})
