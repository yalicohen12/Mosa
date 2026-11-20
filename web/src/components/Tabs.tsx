import type { ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Tabs as RTabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

export interface TabDef { id: string; label: string }

/**
 * Routed tabs on Radix Tabs: the route is the value, each trigger is a real link (/c/AAPL/mc, so middle-click and
 * Back work), Radix supplies tablist/tab/tabpanel roles, roving tabindex and Left/Right/Home/End (focus activates).
 * `children` is the tab panel.
 */
export function Tabs({ base, tabs, active, extra, children }: { base: string; tabs: TabDef[]; active: string; extra?: ReactNode; children?: ReactNode }) {
  const nav = useNavigate()
  const { search } = useLocation()
  const to = (id: string) => ({ pathname: `${base}/${id}`, search })
  return (
    <RTabs value={active} onValueChange={(id) => nav(to(id))}>
      <div className="my-3.5 flex items-center gap-3 border-b border-border pb-2">
        <TabsList aria-label="Valuation views">
          {tabs.map((t) => <TabsTrigger key={t.id} value={t.id} asChild><Link to={to(t.id)}>{t.label}</Link></TabsTrigger>)}
        </TabsList>
        {extra}
      </div>
      <TabsContent value={active}>{children}</TabsContent>
    </RTabs>
  )
}
