import { SlidersHorizontal } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { useMediaQuery } from '../hooks'
import type { SummaryVM } from '../summary'
import { Split } from './Bits'
import { VerdictCompact } from './Summary'

export const MOBILE = '(max-width: 640px)'

/**
 * Desktop: inputs beside the results (as before). Phone (<= 640 px): results first, and a result bar docked at the bottom
 * keeps the value and verdict in view on every scroll position, with the button that opens the inputs in a bottom sheet;
 * the sheet's header keeps the live value visible while editing. Used for the DCF / RI assumptions and the Monte Carlo
 * distributions (`title`).
 */
export function AssumptionsLayout({ vm, panel, children, title = 'Assumptions' }: { vm: SummaryVM; panel: ReactNode; children: ReactNode; title?: string }) {
  const mobile = useMediaQuery(MOBILE)
  const [open, setOpen] = useState(false)
  const { hash, key } = useLocation()
  // a link from the Summary ("edit growth") lands on the field: open the sheet on a phone, then focus it
  useEffect(() => { if (hash && mobile) setOpen(true) }, [hash, key, mobile])
  useEffect(() => {
    if (!hash || (mobile && !open)) return
    const id = setTimeout(() => {
      const el = document.getElementById(hash.slice(1))
      el?.scrollIntoView({ block: 'center' })
      el?.focus({ preventScroll: true })
    }, 80)
    return () => clearTimeout(id)
  }, [hash, key, mobile, open])
  // the docked bottom bar replaces the top sticky bar on a phone (one live value on screen, not two)
  useEffect(() => {
    if (!mobile) return
    const root = document.documentElement
    root.dataset.resultBar = ''
    return () => { delete root.dataset.resultBar }
  }, [mobile])
  if (!mobile) return <Split>{panel}{children}</Split>
  return (
    <div className="flex flex-col gap-3.5">
      {children}
      <div aria-hidden="true" className="h-16" />
      <div
        role="region" aria-label="Result"
        className="fixed inset-x-0 z-40 border-t border-border bg-card/95 px-3 py-2 shadow-[0_-2px_8px_rgb(0_0_0/0.06)] backdrop-blur reduce-transparency:bg-card reduce-transparency:backdrop-blur-none"
        style={{ bottom: 'var(--notice-h, 0px)' }}
      >
        {/* the page already names the company: below 400 px the bar drops the ticker so the button always fits */}
        <VerdictCompact vm={vm} className="gap-2 max-[400px]:[&>strong:first-child]:hidden">
          <Button className="ml-auto min-h-11 shrink-0" onClick={() => setOpen(true)}><SlidersHorizontal aria-hidden="true" />{title}</Button>
        </VerdictCompact>
      </div>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent aria-describedby={undefined} closeLabel={`Close ${title.toLowerCase()}`}>
          <div className="border-b border-border px-4 py-3 pr-14">
            <SheetTitle className="sr-only">{title}</SheetTitle>
            <VerdictCompact vm={vm} />
          </div>
          <div className="overflow-y-auto p-3">{panel}</div>
        </SheetContent>
      </Sheet>
    </div>
  )
}
