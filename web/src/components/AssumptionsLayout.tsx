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
 * Desktop: assumptions beside the results (as before). Phone (<= 640 px): results first; the panel moves into a bottom sheet
 * opened by an "Assumptions" button, and the sheet's header keeps the live value visible while editing.
 */
export function AssumptionsLayout({ vm, panel, children }: { vm: SummaryVM; panel: ReactNode; children: ReactNode }) {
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
  if (!mobile) return <Split>{panel}{children}</Split>
  const button = <Button onClick={() => setOpen(true)}><SlidersHorizontal aria-hidden="true" />Assumptions</Button>
  return (
    <div className="flex flex-col gap-3.5">
      <div className="flex">{button}</div>
      {children}
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent aria-describedby={undefined}>
          <div className="border-b border-border px-4 py-3 pr-14">
            <SheetTitle className="sr-only">Assumptions</SheetTitle>
            <VerdictCompact vm={vm} />
          </div>
          <div className="overflow-y-auto p-3">{panel}</div>
        </SheetContent>
      </Sheet>
    </div>
  )
}
