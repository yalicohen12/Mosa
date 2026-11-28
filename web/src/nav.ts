// One list of app pages (#394): drives the app bar, the phone menu and the command palette's page entries,
// so a page added here is reachable everywhere at once (plan 12 §3, like VIEWS in ADR 031).
export interface NavItem { to: string; label: string; palette: string }

export const NAV: readonly NavItem[] = [
  { to: '/', label: 'Home', palette: 'Home: search and watchlist' },
  { to: '/backtest', label: 'Backtest', palette: 'Backtest: buy below value, sell above, across the market' },
  { to: '/portfolio', label: 'Portfolio', palette: 'Portfolio: what the Mosa value rule would hold today' },
  { to: '/journal', label: 'Journal', palette: 'Journal: theses and calibration' },
  { to: '/methodology', label: 'Methodology', palette: 'Methodology: how values are calculated' },
  { to: '/glossary', label: 'Glossary', palette: 'Glossary' },
  { to: '/settings', label: 'Settings', palette: 'Settings: theme and verdict thresholds' },
]

/** The palette listens for this, so any button can open it without sharing React state. */
export const OPEN_PALETTE = 'mosa:open-palette'
export const openPalette = () => window.dispatchEvent(new Event(OPEN_PALETTE))

/** `aria-current` match: Home only on "/", other pages on their prefix. */
export const isCurrent = (to: string, pathname: string) => (to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(`${to}/`))
