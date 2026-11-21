import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Tabs as RTabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn } from '@/lib/utils'

export interface TabDef { id: string; label: string }

/**
 * Routed tabs on Radix Tabs: the route is the value, each trigger is a real link (/c/AAPL/mc, so middle-click and
 * Back work), Radix supplies tablist/tab/tabpanel roles, roving tabindex and Left/Right/Home/End. Activation is manual
 * (Enter/Space or click): arrowing past Monte Carlo must not start a simulation, and switching replaces the history entry
 * so Back leaves the company instead of stepping through tabs (#79).
 * `children` is the tab panel.
 */
export function Tabs({ base, tabs, active, extra, children }: { base: string; tabs: TabDef[]; active: string; extra?: ReactNode; children?: ReactNode }) {
  const nav = useNavigate()
  const { search } = useLocation()
  const to = (id: string) => ({ pathname: `${base}/${id}`, search })
  const { ref, fade } = useScrollEdges(active)
  return (
    <RTabs value={active} activationMode="manual" onValueChange={(id) => nav(to(id), { replace: true })}>
      <div className="my-3.5 flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-border pb-2">
        {/* narrow screens: the list gets its own row and scrolls sideways; the active tab is kept in view and a fade marks
            the side with more tabs, so nothing is silently clipped (#58) */}
        <TabsList ref={ref} aria-label="Valuation views" className={cn('min-w-0 snap-x [scrollbar-width:none] max-[640px]:basis-full', fade)}>
          {tabs.map((t) => <TabsTrigger key={t.id} value={t.id} asChild className="snap-start pointer-coarse:min-h-11 pointer-coarse:content-center"><Link to={to(t.id)} replace>{t.label}</Link></TabsTrigger>)}
        </TabsList>
        {extra}
      </div>
      <TabsContent value={active}>{children}</TabsContent>
    </RTabs>
  )
}

const MASK = { both: '[mask-image:linear-gradient(to_right,transparent,black_24px,black_calc(100%-24px),transparent)]', left: '[mask-image:linear-gradient(to_right,transparent,black_24px)]', right: '[mask-image:linear-gradient(to_left,transparent,black_24px)]' } as const

/** Keeps the active tab scrolled into view and reports which edges hide more tabs (for the fade). */
function useScrollEdges(active: string) {
  const ref = useRef<HTMLDivElement>(null)
  const [edges, setEdges] = useState({ l: false, r: false })
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const update = () => setEdges({ l: el.scrollLeft > 1, r: el.scrollLeft + el.clientWidth < el.scrollWidth - 1 })
    // horizontal only: scrollIntoView could also scroll the page on load
    const tab = el.querySelector<HTMLElement>('[data-state="active"]')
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
  }, [active])
  return { ref, fade: edges.l && edges.r ? MASK.both : edges.l ? MASK.left : edges.r ? MASK.right : undefined }
}
