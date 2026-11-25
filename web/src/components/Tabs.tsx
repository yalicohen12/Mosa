import type { ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Tabs as RTabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn } from '@/lib/utils'
import { useScrollEdges } from '@/lib/useScrollEdges'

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
