import { useEffect, useRef, useState, type ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** True when `v` moved at least `rel` (fraction) away from the reference; pure so it can be tested. First value (null before) never counts. */
export const movedMeaningfully = (ref: number | null | undefined, v: number | null | undefined, rel: number) =>
  ref != null && v != null && Number.isFinite(ref) && Number.isFinite(v) && Math.abs(v - ref) >= rel * Math.max(Math.abs(ref), 1e-9)

/**
 * One-time gentle highlight (a fading overlay: opacity only, no confetti) when `value` has moved >= `rel` since the
 * last highlight. Small slider nudges accumulate against the last reference, so a long drag flashes once, not per tick.
 * Children are never remounted, so a spring inside keeps its velocity. Reduced motion: no animation (CSS).
 */
export function Flash({ value, rel = 0.05, className, children }: { value: number | null | undefined; rel?: number; className?: string; children: ReactNode }) {
  const ref = useRef<number | null | undefined>(value)
  const [n, setN] = useState(0)
  useEffect(() => {
    if (ref.current == null) ref.current = value
    else if (movedMeaningfully(ref.current, value, rel)) { ref.current = value; setN((k) => k + 1) }
  }, [value, rel])
  return (
    <div className={cn('relative', className)}>
      {n > 0 && <span key={n} className="flash-overlay" aria-hidden="true" />}
      {children}
    </div>
  )
}
