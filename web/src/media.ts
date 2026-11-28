import { useSyncExternalStore } from 'react'

/** Live `matchMedia` match through `useSyncExternalStore`: tear-free, and false on the server or where matchMedia is
 *  missing (jsdom). The one implementation behind the compact-layout, reduced-motion and colour-scheme checks (#66). */
export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (cb) => {
      const mq = typeof window !== 'undefined' ? window.matchMedia?.(query) : undefined
      mq?.addEventListener('change', cb)
      return () => mq?.removeEventListener('change', cb)
    },
    () => typeof window !== 'undefined' && !!window.matchMedia?.(query).matches,
    () => false,
  )
}

export const REDUCED_MOTION = '(prefers-reduced-motion: reduce)'
export const REDUCED_TRANSPARENCY = '(prefers-reduced-transparency: reduce)'
export const MORE_CONTRAST = '(prefers-contrast: more)'

export const usePrefersReducedTransparency = () => useMedia(REDUCED_TRANSPARENCY)
export const usePrefersMoreContrast = () => useMedia(MORE_CONTRAST)
