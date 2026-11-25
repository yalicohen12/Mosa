// Colour theme preference (ADR 032, #49): System, Light or Dark, persisted on this device and applied to <html> as a resolved
// data-theme ("light" | "dark"), so CSS has one switch and charts re-theme through the theme store in theme.ts.
// index.html runs the same resolution inline before first paint (no flash); keep THEME_KEY and the colours in sync with it.
import { useSyncExternalStore } from 'react'

export type ThemePref = 'system' | 'light' | 'dark'
export type ResolvedTheme = 'light' | 'dark'

export const THEME_KEY = 'mosa:theme'
export const THEME_PREFS: readonly ThemePref[] = ['system', 'light', 'dark']
/** Browser-UI colour (theme-color meta) per theme: the page --background. */
export const THEME_COLOR: Record<ResolvedTheme, string> = { light: '#f7f7f4', dark: '#111417' }

const DARK_QUERY = '(prefers-color-scheme: dark)'

export const parseThemePref = (v: unknown): ThemePref => (THEME_PREFS.includes(v as ThemePref) ? (v as ThemePref) : 'system')

function storedPref(): ThemePref {
  try { return parseThemePref(localStorage.getItem(THEME_KEY)) } catch { return 'system' }
}

const systemDark = () => typeof window.matchMedia === 'function' && window.matchMedia(DARK_QUERY).matches

export const resolveTheme = (pref: ThemePref, osDark: boolean): ResolvedTheme => (pref === 'system' ? (osDark ? 'dark' : 'light') : pref)

let pref: ThemePref = storedPref()
let resolved: ResolvedTheme = resolveTheme(pref, systemDark())
const listeners = new Set<() => void>()

/** Writes the resolved theme to <html> and the browser-UI colour; a no-op when nothing changed. */
function apply() {
  const next = resolveTheme(pref, systemDark())
  const root = document.documentElement
  const changed = next !== resolved || root.dataset.theme !== next
  resolved = next
  if (root.dataset.theme !== next) root.dataset.theme = next
  // System keeps the two media-scoped metas from index.html; an explicit choice pins both to the chosen theme's colour
  document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]').forEach((m) => {
    const own = m.media.includes('dark') ? THEME_COLOR.dark : THEME_COLOR.light
    m.content = pref === 'system' ? own : THEME_COLOR[next]
  })
  return changed
}

function notify() { listeners.forEach((f) => f()) }

function subscribe(f: () => void) {
  listeners.add(f)
  return () => { listeners.delete(f) }
}

export function setThemePref(next: ThemePref) {
  pref = next
  try {
    if (next === 'system') localStorage.removeItem(THEME_KEY)
    else localStorage.setItem(THEME_KEY, next)
  } catch { /* storage unavailable: the choice lasts for this page */ }
  apply()
  notify()
}

let detach: (() => void) | undefined
/**
 * App start: re-reads the stored preference, applies it, and keeps following the OS scheme (while on System) and other
 * tabs' choices for the life of the page, whether or not a component is subscribed. Returns a detach (tests).
 */
export function initColorTheme(): () => void {
  detach?.()
  pref = storedPref()
  apply()
  notify()
  const mq = typeof window.matchMedia === 'function' ? window.matchMedia(DARK_QUERY) : undefined
  const onOs = () => { if (pref === 'system' && apply()) notify() }
  const onStorage = (e: StorageEvent) => {
    if (e.key !== THEME_KEY) return
    pref = parseThemePref(e.newValue)
    apply(); notify()
  }
  mq?.addEventListener('change', onOs)
  window.addEventListener('storage', onStorage)
  const off = () => { mq?.removeEventListener('change', onOs); window.removeEventListener('storage', onStorage); detach = undefined }
  detach = off
  return off
}

export const useThemePref = (): ThemePref => useSyncExternalStore(subscribe, () => pref)
export const useResolvedTheme = (): ResolvedTheme => useSyncExternalStore(subscribe, () => resolved)
