import { Menu, Monitor, Moon, Search, Sun } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { cn } from '@/lib/utils'
import { setThemePref, useThemePref, type ThemePref } from '../colorTheme'
import { isCurrent, NAV, openPalette } from '../nav'

const THEMES: readonly [ThemePref, string, typeof Sun][] = [['system', 'System theme', Monitor], ['light', 'Light theme', Sun], ['dark', 'Dark theme', Moon]]

/** System / Light / Dark in one always-visible control (#49, ADR 032); the same preference as Settings › Appearance. */
export function ThemeControl({ className }: { className?: string }) {
  const pref = useThemePref()
  return (
    <ToggleGroup type="single" value={pref} onValueChange={(v) => { if (v) setThemePref(v as ThemePref) }} aria-label="Theme" className={className}>
      {THEMES.map(([v, label, Icon]) => (
        <ToggleGroupItem key={v} value={v} aria-label={label} title={label} className="px-2 pointer-coarse:min-h-11 pointer-coarse:min-w-11">
          <Icon aria-hidden className="size-4" />
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  )
}

const link = 'rounded-md px-2.5 py-1.5 text-sm no-underline outline-ring focus-visible:outline-2 hover:bg-accent'

/**
 * Global app bar (#394, plan 12 §3): home, search (opens the ⌘K palette), the app pages and the theme control on every
 * route. Not sticky, so it can never hide focused content (WCAG 2.4.11). Phones keep search and theme in the bar and move
 * the page links into a menu sheet.
 */
export function AppBar() {
  const { pathname } = useLocation()
  const [menu, setMenu] = useState(false)
  return (
    <header className="border-b border-border bg-card">
      <div className="mx-auto flex max-w-[1500px] items-center gap-2 px-4 py-2">
        <Link to="/" className="mr-1 text-lg font-semibold tracking-tight text-foreground no-underline outline-ring focus-visible:outline-2" aria-label="Mosa home">Mosa</Link>
        <button type="button" onClick={openPalette}
          className="flex h-9 min-w-0 flex-1 items-center gap-2 rounded-md border border-input bg-background px-3 text-left text-sm text-muted-foreground outline-ring focus-visible:outline-2 sm:max-w-[420px] pointer-coarse:min-h-11">
          <Search aria-hidden className="size-4 shrink-0" />
          <span className="truncate">Search ticker or company…</span>
          <kbd className="ml-auto hidden rounded border border-border px-1.5 font-mono text-xs sm:inline">⌘K</kbd>
        </button>
        <nav aria-label="Main" className="ml-auto hidden items-center gap-0.5 md:flex">
          {NAV.map((n) => (
            <Link key={n.to} to={n.to} aria-current={isCurrent(n.to, pathname) ? 'page' : undefined}
              className={cn(link, isCurrent(n.to, pathname) ? 'font-semibold text-foreground' : 'text-muted-foreground')}>{n.label}</Link>
          ))}
        </nav>
        <ThemeControl className="hidden sm:flex" />
        <button type="button" className="rounded-md p-2 outline-ring focus-visible:outline-2 hover:bg-accent md:hidden pointer-coarse:min-h-11 pointer-coarse:min-w-11"
          aria-label="Menu" aria-expanded={menu} onClick={() => setMenu(true)}>
          <Menu aria-hidden className="size-5" />
        </button>
      </div>
      <Sheet open={menu} onOpenChange={setMenu}>
        <SheetContent aria-describedby={undefined} className="!inset-y-0 !left-auto !right-0 !top-0 !bottom-auto h-dvh max-h-none w-[min(320px,100vw)] rounded-none border-l border-t-0 p-4">
          <SheetTitle className="mb-3 text-base font-semibold">Menu</SheetTitle>
          <nav aria-label="Main">
            <ul className="m-0 flex list-none flex-col gap-1 p-0">
              {NAV.map((n) => (
                <li key={n.to}>
                  <Link to={n.to} onClick={() => setMenu(false)} aria-current={isCurrent(n.to, pathname) ? 'page' : undefined}
                    className={cn(link, 'flex min-h-11 items-center text-base', isCurrent(n.to, pathname) ? 'font-semibold text-foreground' : 'text-foreground')}>{n.label}</Link>
                </li>
              ))}
            </ul>
          </nav>
          <p className="mb-2 mt-5 text-sm text-muted-foreground">Theme</p>
          <ThemeControl />
        </SheetContent>
      </Sheet>
    </header>
  )
}
