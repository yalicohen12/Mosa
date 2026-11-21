import { useEffect, useRef } from 'react'
import { create } from 'zustand'

/** Screen-reader announcements go through two app-level live regions (#80), so a result or an error is read once instead of
 *  by every component that happens to show it. `polite` for settled results and completions, `assertive` only for failures. */
export type Politeness = 'polite' | 'assertive'

interface AnnounceState { polite: string; assertive: string; seq: number }
export const useAnnouncer = create<AnnounceState>(() => ({ polite: '', assertive: '', seq: 0 }))

/** Announce now. The same text twice in a row is still read: the region is cleared first, then filled on the next frame. */
export function announce(message: string, politeness: Politeness = 'polite') {
  if (!message) return
  useAnnouncer.setState((s) => ({ [politeness]: '', seq: s.seq + 1 }) as Partial<AnnounceState>)
  const seq = useAnnouncer.getState().seq
  const fill = () => { if (useAnnouncer.getState().seq === seq) useAnnouncer.setState({ [politeness]: message } as Partial<AnnounceState>) }
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(fill)
  else setTimeout(fill, 0)
}

/**
 * Announce `message` once it has been stable for `debounceMs`, and only when it differs from the last one this hook read
 * out. Pass null while the value is still moving (e.g. a slider drag in flight), so nothing is read until it settles.
 */
export function useAnnounce(message: string | null | undefined, { debounceMs = 800, politeness = 'polite' as Politeness } = {}) {
  const last = useRef<string | null>(null)
  useEffect(() => {
    if (!message || message === last.current) return
    const t = setTimeout(() => { last.current = message; announce(message, politeness) }, debounceMs)
    return () => clearTimeout(t)
  }, [message, debounceMs, politeness])
}
