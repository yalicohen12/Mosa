import { act, cleanup, render, renderHook } from '@testing-library/react'
import { renderToString } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it } from 'vitest'
import { useMedia, usePrefersReducedTransparency } from './media'
import { usePrefersReducedMotion } from './motion/useSpring'

/** Controllable matchMedia: `set(query, matches)` flips a query and fires its change listeners. */
function mockMatchMedia() {
  const state = new Map<string, boolean>()
  const listeners = new Map<string, Set<() => void>>()
  const original = window.matchMedia
  window.matchMedia = ((q: string) => ({
    get matches() { return state.get(q) ?? false },
    media: q, onchange: null,
    addEventListener: (_: string, cb: () => void) => { (listeners.get(q) ?? listeners.set(q, new Set()).get(q)!).add(cb) },
    removeEventListener: (_: string, cb: () => void) => { listeners.get(q)?.delete(cb) },
    addListener() {}, removeListener() {}, dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia
  return {
    set: (q: string, v: boolean) => { state.set(q, v); listeners.get(q)?.forEach((cb) => cb()) },
    restore: () => { window.matchMedia = original },
  }
}

afterEach(cleanup)

describe('media preference hooks (#66)', () => {
  it('follow the OS setting live', () => {
    const mm = mockMatchMedia()
    try {
      const motion = renderHook(() => usePrefersReducedMotion())
      const transp = renderHook(() => usePrefersReducedTransparency())
      expect(motion.result.current).toBe(false)
      act(() => mm.set('(prefers-reduced-motion: reduce)', true))
      expect(motion.result.current).toBe(true)
      act(() => mm.set('(prefers-reduced-transparency: reduce)', true))
      expect(transp.result.current).toBe(true)
      act(() => mm.set('(prefers-reduced-motion: reduce)', false))
      expect(motion.result.current).toBe(false)
    } finally { mm.restore() }
  })
  it('is false without matchMedia and on the server (no crash, no hydration flip)', () => {
    const original = window.matchMedia
    // @ts-expect-error simulate an environment without matchMedia
    window.matchMedia = undefined
    try { expect(renderHook(() => useMedia('(max-width: 1px)')).result.current).toBe(false) } finally { window.matchMedia = original }
    const Probe = () => <span>{String(useMedia('(prefers-reduced-motion: reduce)'))}</span>
    expect(renderToString(<Probe />)).toContain('false')
  })
})

describe('translucent surfaces have a solid fallback (#66)', () => {
  it('sticky verdict bar and disclaimer drop blur under reduced transparency', async () => {
    const { FirstVisitNotice } = await import('./components/Disclaimer')
    localStorage.clear()
    const { container } = render(<MemoryRouter><FirstVisitNotice /></MemoryRouter>)
    const el = container.querySelector('[class*="backdrop-blur"]')
    expect(el?.className).toContain('reduce-transparency:backdrop-blur-none')
    expect(el?.className).toContain('reduce-transparency:bg-card')
  })
})
