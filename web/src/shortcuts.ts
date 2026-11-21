import { TAB_IDS, type Tab } from './summary'
import type { Origin } from './urlstate'

/** Keyboard model (#73). Pure helpers so the routing and guards are tested without a DOM. */

export const TAB_LABEL: Record<Tab, string> = { summary: 'Summary', overview: 'Overview', dcf: 'Valuation (DCF or residual income)', mc: 'Monte Carlo', rel: 'Relative', financials: 'Financials', quality: 'Quality' }

/** Single-letter shortcuts never fire while the user is typing or inside a dialog. */
export function isTyping(el: Element | null): boolean {
  if (!el || el === document.body) return false
  return el.matches('input, textarea, select, [contenteditable=""], [contenteditable="true"]') || el.closest('[role="dialog"]') !== null
}

/** The company page a path shows, if any: /c/AAPL/mc -> { ticker: 'AAPL', tab: 'mc' }. */
export function companyRoute(pathname: string): { ticker: string; tab: string | null } | null {
  const m = /^\/c\/([^/]+)(?:\/([^/]+))?\/?$/.exec(pathname)
  return m ? { ticker: decodeURIComponent(m[1]).toUpperCase(), tab: m[2] ?? null } : null
}

/** Opening another ticker keeps the tab you are on (#73 acceptance: ⌘K, type, Enter lands on /c/<T>/<current tab>). */
export function tickerPath(ticker: string, pathname: string): string {
  const t = encodeURIComponent(ticker.trim().toUpperCase())
  const tab = companyRoute(pathname)?.tab
  return tab && (TAB_IDS as readonly string[]).includes(tab) ? `/c/${t}/${tab}` : `/c/${t}`
}

/** 1-7 switch tabs; B / N / U apply the bear, base (normal) and bull scenarios. */
export const TAB_KEYS: Record<string, Tab> = Object.fromEntries(TAB_IDS.map((t, i) => [String(i + 1), t]))
export const SCENARIO_KEYS: Record<string, Origin> = { b: 'bear', n: 'base', u: 'bull' }

export const SHORTCUTS: [keys: string, what: string][] = [
  ['⌘K or Ctrl+K', 'Open the command palette'],
  ['/', 'Open the command palette (when not typing)'],
  ['?', 'Show these shortcuts'],
  ['1 – 7', 'Company page: Summary, Overview, Valuation, Monte Carlo, Relative, Financials, Quality'],
  ['B / N / U', 'Company page: apply the bear, base or bull scenario'],
  ['↑ ↓ Enter', 'Move through a list and open the highlighted item'],
  ['Esc', 'Close the palette or a popover'],
]
