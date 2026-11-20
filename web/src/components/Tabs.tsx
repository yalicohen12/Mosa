import type { KeyboardEvent, ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

export interface TabDef { id: string; label: string }
const tabId = (id: string) => `tab-${id}`
export const panelId = 'tabpanel'

/** Routed ARIA tabs: each tab is a link (/c/AAPL/mc), roving tabindex, arrow/Home/End move and activate. */
export function Tabs({ base, tabs, active, extra }: { base: string; tabs: TabDef[]; active: string; extra?: ReactNode }) {
  const nav = useNavigate()
  const { search } = useLocation()
  const to = (id: string) => ({ pathname: `${base}/${id}`, search })
  const onKey = (e: KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === active)
    const j = e.key === 'ArrowRight' ? (i + 1) % tabs.length : e.key === 'ArrowLeft' ? (i - 1 + tabs.length) % tabs.length : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : -1
    if (j < 0) return
    e.preventDefault()
    nav(to(tabs[j].id))
    requestAnimationFrame(() => document.getElementById(tabId(tabs[j].id))?.focus())
  }
  return (
    <div className="tabbar">
      <div className="tabs" role="tablist" aria-label="Valuation views" onKeyDown={onKey}>
        {tabs.map((t) => (
          <Link key={t.id} id={tabId(t.id)} to={to(t.id)} role="tab" aria-selected={t.id === active} aria-controls={panelId} tabIndex={t.id === active ? 0 : -1} className="tab">{t.label}</Link>
        ))}
      </div>
      {extra}
    </div>
  )
}

export function TabPanel({ active, children }: { active: string; children: ReactNode }) {
  return <div id={panelId} role="tabpanel" aria-labelledby={tabId(active)} tabIndex={0}>{children}</div>
}
