import { useEffect, useState } from 'react'

/** True only once `on` has been true for `ms` (turns off immediately). Keeps fast requests from flashing a pending state. */
export function useDelayedFlag(on: boolean, ms: number): boolean {
  const [v, setV] = useState(false)
  useEffect(() => {
    if (!on) { setV(false); return }
    const id = setTimeout(() => setV(true), ms)
    return () => clearTimeout(id)
  }, [on, ms])
  return v
}
