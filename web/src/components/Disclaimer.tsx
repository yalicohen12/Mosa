import { type RefObject, useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { acknowledgeNotice, DISCLAIMER, DISCLAIMER_SHORT, noticeAcknowledged } from '../legal/disclaimer'

/** One-line reminder placed next to headline outputs (Monte Carlo, blended value). */
export function InlineDisclaimer({ className }: { className?: string }) {
  return (
    <p className={cn('m-0 text-xs text-muted-foreground', className)}>
      {DISCLAIMER_SHORT} <Link className="text-primary" to="/methodology">How this is calculated</Link>
    </p>
  )
}

/** Publishes the notice's height as --notice-h so the page reserves that space (body padding, sticky panel heights). */
function useReserveSpace(el: RefObject<HTMLElement | null>, open: boolean) {
  useLayoutEffect(() => {
    const root = document.documentElement
    const node = el.current
    if (!open || !node) return
    const set = () => root.style.setProperty('--notice-h', `${Math.ceil(node.getBoundingClientRect().height)}px`)
    set()
    const ro = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(set)
    ro?.observe(node)
    return () => { ro?.disconnect(); root.style.setProperty('--notice-h', '0px') }
  }, [el, open])
}

/** First-visit notice. Not a modal: it never blocks the page, and it stays dismissed (per browser) once acknowledged.
 *  Docked at the bottom, but the page reserves its height (see --notice-h), so it never covers content or controls. */
export function FirstVisitNotice() {
  const [open, setOpen] = useState(() => !noticeAcknowledged())
  const ref = useRef<HTMLElement>(null)
  useReserveSpace(ref, open)
  if (!open) return null
  return (
    <section ref={ref} aria-label="Disclaimer" className="fixed inset-x-0 bottom-0 z-50 border-t border-border bg-card/95 px-4 py-3 shadow-lg backdrop-blur-sm reduce-transparency:bg-card reduce-transparency:backdrop-blur-none">
      <div className="mx-auto flex max-w-[1100px] flex-col gap-2 text-sm sm:flex-row sm:items-center sm:gap-4">
        <p className="m-0 flex-1">
          <strong>Before you start.</strong> {DISCLAIMER} <Link className="text-primary" to="/methodology">Methodology</Link>
        </p>
        <Button onClick={() => { acknowledgeNotice(); setOpen(false) }}>I understand</Button>
      </div>
    </section>
  )
}
