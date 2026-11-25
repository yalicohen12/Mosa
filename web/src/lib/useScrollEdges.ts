import { useEffect, useRef, useState } from 'react'

const MASK = { both: '[mask-image:linear-gradient(to_right,transparent,black_24px,black_calc(100%-24px),transparent)]', left: '[mask-image:linear-gradient(to_right,transparent,black_24px)]', right: '[mask-image:linear-gradient(to_left,transparent,black_24px)]' } as const

/**
 * Keeps the active item scrolled into view and reports which edges hide more items (for the fade).
 * `activeSelector` finds the active item inside the scroller (Radix tabs mark it data-state, router links aria-current).
 */
export function useScrollEdges<T extends HTMLElement = HTMLDivElement>(active: string, activeSelector = '[data-state="active"]') {
  const ref = useRef<T>(null)
  const [edges, setEdges] = useState({ l: false, r: false })
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const update = () => setEdges({ l: el.scrollLeft > 1, r: el.scrollLeft + el.clientWidth < el.scrollWidth - 1 })
    // horizontal only: scrollIntoView could also scroll the page on load
    const tab = el.querySelector<HTMLElement>(activeSelector)
    if (tab) {
      const t = tab.getBoundingClientRect(), b = el.getBoundingClientRect()
      const pad = 28 // clear the 24 px edge fade, so the active tab is never under it
      if (t.left < b.left + pad) el.scrollLeft -= b.left + pad - t.left
      else if (t.right > b.right - pad) el.scrollLeft += t.right - (b.right - pad)
    }
    const ro = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(update)
    ro?.observe(el)
    el.addEventListener('scroll', update, { passive: true })
    const id = requestAnimationFrame(update)
    return () => { ro?.disconnect(); el.removeEventListener('scroll', update); cancelAnimationFrame(id) }
  }, [active, activeSelector])
  return { ref, fade: edges.l && edges.r ? MASK.both : edges.l ? MASK.left : edges.r ? MASK.right : undefined }
}
