import type { ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Tabs as RTabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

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
  return (
    <RTabs value={active} activationMode="manual" onValueChange={(id) => nav(to(id), { replace: true })}>
      <div className="my-3.5 flex items-center gap-3 border-b border-border pb-2">
        <TabsList aria-label="Valuation views">
          {tabs.map((t) => <TabsTrigger key={t.id} value={t.id} asChild><Link to={to(t.id)} replace>{t.label}</Link></TabsTrigger>)}
        </TabsList>
        {extra}
      </div>
      <TabsContent value={active}>{children}</TabsContent>
    </RTabs>
  )
}
