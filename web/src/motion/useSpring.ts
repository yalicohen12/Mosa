import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { atRest, step, type SpringState } from './spring'
import { SPRING, type SpringConfig } from './tokens'

const MQ = '(prefers-reduced-motion: reduce)'
const sub = (cb: () => void) => {
  const mq = window.matchMedia?.(MQ)
  mq?.addEventListener('change', cb)
  return () => mq?.removeEventListener('change', cb)
}
export const prefersReducedMotion = () => !!window.matchMedia?.(MQ).matches
export const usePrefersReducedMotion = () => useSyncExternalStore(sub, prefersReducedMotion, () => false)

/**
 * Presentation value that springs toward `target`. Interrupt-safe: a new target re-targets from the current
 * position AND velocity (never from the old target). Under prefers-reduced-motion it is the target itself, synchronously.
 * `eps` is the rest threshold in value units (0.005 for dollars, 0.00005 for fractions).
 */
export function useSpring(target: number | null | undefined, cfg: SpringConfig = SPRING.settle, eps = 0.005): number | null {
  const reduce = usePrefersReducedMotion()
  const t = target != null && Number.isFinite(target) ? target : null
  const [shown, setShown] = useState<number | null>(t)
  const s = useRef<SpringState | null>(t == null ? null : { x: t, v: 0 })
  useEffect(() => {
    if (t == null || reduce || s.current == null) { s.current = t == null ? null : { x: t, v: 0 }; setShown(t); return }
    let raf = 0, last = performance.now()
    const tick = (now: number) => {
      const dt = Math.min(0.064, (now - last) / 1000) // clamp after a hidden-tab pause
      last = now
      let n = s.current!
      for (let i = 0; i < 4; i++) n = step(n, t, cfg, dt / 4)
      if (atRest(n, t, eps)) { s.current = { x: t, v: 0 }; setShown(t); return }
      s.current = n
      setShown(n.x)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [t, cfg, eps, reduce])
  return reduce ? t : shown
}
export const useAnimatedNumber = useSpring
