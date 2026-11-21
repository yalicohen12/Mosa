import { useState } from 'react'

/**
 * Live-input request coalescer (plan 06 §3, #5): leading edge, at most one request in flight, latest value wins.
 * Returns the value to request, `settle(inFlight)` and `pending`, which the caller invokes during render with the
 * in-flight state of the request for that value. While idle a new value goes out at once; while busy the
 * newest value waits and is sent when the request settles. Unlike a trailing debounce, a continuous slider
 * drag keeps sending requests instead of none until the hand pauses.
 * A change of `scope` (e.g. the ticker) adopts the new value at once, so one ticker's inputs are never
 * requested for another.
 */
export function useCoalesced<T>(value: T, scope: string = '') {
  const [s, setS] = useState({ scope, sent: value })
  const sent = s.scope === scope ? s.sent : value
  if (s.scope !== scope) setS({ scope, sent: value }) // setState during render: React re-renders this component at once
  const pending = !Object.is(sent, value) && JSON.stringify(sent) !== JSON.stringify(value)
  const settle = (inFlight: boolean) => {
    if (!inFlight && pending) setS({ scope, sent: value })
  }
  /** `pending`: the value on screen has not been requested yet (compared by content, not identity). */
  return [sent, settle, pending] as const
}
