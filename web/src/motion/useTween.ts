import { useEffect, useRef, useState } from 'react'
import { DUR } from './tokens'
import { usePrefersReducedMotion } from './useSpring'

const easeOut = (k: number) => 1 - (1 - k) ** 3

/** Time-based tween of any value through `lerp`. Interrupt-safe (a new target starts from what is on screen); reduced motion returns the target. */
export function useTween<T>(target: T, lerp: (a: T, b: T, k: number) => T, ms: number = DUR.chart): T {
  const reduce = usePrefersReducedMotion()
  const [shown, setShown] = useState(target)
  const cur = useRef(target)
  const fn = useRef(lerp)
  fn.current = lerp
  useEffect(() => {
    const from = cur.current
    if (reduce || from == null || from === target) { cur.current = target; setShown(target); return }
    const t0 = performance.now()
    let raf = 0
    const tick = (now: number) => {
      const k = Math.min(1, (now - t0) / ms)
      cur.current = k >= 1 ? target : fn.current(from, target, easeOut(k))
      setShown(cur.current)
      if (k < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, ms, reduce])
  return reduce ? target : shown
}
