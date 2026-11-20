# Frontend

Stack: **Vite + React + TypeScript + Apache ECharts** (via `echarts-for-react` or direct). Rationale in [decisions](decisions.md).

## Pages / views
1. **Search / home**: ticker search, recent tickers.
2. **Company valuation** (main): header (price, intrinsic value, margin of safety), tabs:
   - *Overview*: price vs intrinsic value, football field (DCF, multiples, 52w range).
   - *DCF*: assumption panel (sliders + numeric inputs, scenario presets), forecast table, terminal-value share, sensitivity heatmap, reverse DCF.
   - *Relative*: multiples vs own history and peers.
   - *Monte Carlo*: distribution editor, histogram with price marker, percentile table, P(value>price), tornado.
   - *Financials*: historical statements and ratios, data-quality flags.

## State and data flow
- Assumptions live in one client-side store (React state/zustand). On change, debounced (~150 ms) POST to `/valuation`; stale responses are dropped. Monte Carlo is run on demand (button) or debounced with a larger delay.
- Server state via TanStack Query.

## Charts needed
Line (price/value), football field (floating bars), heatmap (sensitivity), histogram (MC), tornado (horizontal bars), fan chart for forecast bands.

## Conventions
Dark/light via CSS variables, mobile-friendly layout, no component library at first (plain CSS modules); add one only if forms get painful.

## Implementation notes (2026-11-20)
Built in `web/src`: `store.ts` (zustand), `hooks.ts` (debounce + queries), `bounds.ts` (slider limits from API), `theme.ts` (chart colours from CSS variables), `components/` (AssumptionPanel, SliderField, Results, both charts), `pages/Pages.tsx`. Fixtures in `src/fixtures/` run with `VITE_USE_FIXTURES=1`. Checks: `npx tsc --noEmit`, `npx vitest run` (6 tests), `npm run build`. Run the app with `./dev.sh` (API :8000, Vite :5173 with `/api` proxy); production: `npm --prefix web run build` then uvicorn serves `web/dist`.

### Relative tab (2026-11-20)
`components/Relative.tsx` (blend card with 300 ms-debounced DCF-weight slider, football field, multiples table, 5 history small multiples, peers panel + editor), pure helpers in `relative.ts` (`fieldRows` adds greyed n/m rows for multiples the API omitted from `football_field.bars`; tested), `useRelative` in `hooks.ts`, `getRelative`/`putPeers` in `api/client.ts` (fixture `fixtures/relative.json`). Peer edits are drafted locally and sent with Apply (each PUT recomputes peers, ~10 s, spinner shown). D&A badges come from company `data_quality` (field `da` / `ttm_*_from_fy`) since `/relative` does not return them, and appear on EV/EBITDA for the company only; peer rows carry no flags.

### Residual income (2026-11-20)
Financials: `/company` returns `model:"ri"` (default `"fcff"`); `pages/Pages.tsx` dispatches to `RICompany`. Assumptions in `useRI` (store.ts, persisted per ticker in localStorage), panel/results in `components/RI.tsx`, slider limits `RI_LIMITS` in `bounds.ts`, pure helpers `ri.ts`. Sensitivity and Monte Carlo send `model:"ri"` (Ke x roe_end grid; MC vars roe_start, roe_end, payout, cost_of_equity, terminal_growth). Relative tab for financials shows P/E, P/B, P/TBV (`multsFor` in `relative.ts`). Fixtures: `company-ri.json` (JPM), `company-ri-sofi.json` (SOFI), `valuation-ri.json`, `sensitivity-ri.json`, `mc-*-ri.json`, `relative-ri.json`.

### UI foundation (2026-11-20, branch `feat/ui-foundation`)
Implements the P0 items of `docs/roadmap/ui-ux-review.md` (trust, a11y, not losing work, code-splitting). Verify: `cd web && npx tsc -b && npx vitest run && npm run build` (`tsc --noEmit` alone checks nothing here: the root tsconfig only holds references).

**Tokens and colour semantics** (`index.css`, light and dark). Names follow shadcn/ui (`--background --foreground --card --popover --primary --muted --muted-foreground --accent --destructive --border --input --ring --radius`) plus domain tokens (`--undervalued --overvalued --warn --pos --neg --heat-*`), bare hex values. Meaning: teal `--primary` = interactive and "your value"; blue `--undervalued` / orange `--overvalued` = valuation (review Q5a, replaces green/red; red `--destructive` is errors only); amber `--warn` = data warnings; reverse-DCF delta is neutral ink with arrows; the heatmap ramp is orange to card to blue. `--input` (>= 3:1) is the border for interactive controls, `--border` is for dividers only. Contrast (WCAG, computed from the hex values), light / dark: capped badge and warning text on `--warn-bg` 5.24 / 7.81 (was 1.8 and 3.6); input border on card 3.68 / 3.56 (was 1.38); undervalued text on card 6.22 / 7.10, overvalued 5.46 / 8.24 (old `--pos` 4.0); muted text on page 5.33 / 6.73; destructive on card 6.57 / 6.74; primary button text 6.41 / 8.57; heatmap label ink on the ramp ends 7.4 to 10.6. `prefers-reduced-motion` collapses all animation and transition. Chart colours are read through `theme.ts` (chart key to CSS variable map).

**Labels.** The scenario-weighted value of bear/base/bull is "Scenario-weighted"; the Relative tab's DCF-times-w plus multiples value is "DCF + multiples mix". Negative money renders as a true minus before the `$` and never `-$0.00` (`format.ts`).

**Data quality.** `dataQuality.ts` maps field ids and flag codes to human labels and merges backend `data_quality` with engine `warnings` (worst first). `components/Notes.tsx`: header badge (`Data OK` / `N data warnings` / `Low confidence`, links to the panel), `WarningsPanel` (warnings and critical items always open above the tabs; info notes fold into "background notes"), `ReliabilityBanner` for the optional `reliability: {level: ok|low|unusable, reasons}` on `/companies/{t}` (rendered when present and not `ok`, ignored when absent; it also drives the badge). `unsupported` companies keep the existing state with the server's `reason`.

**Routing, tabs, titles.** Routes: `/` (Search), `/c/:ticker/:tab?` (tabs `overview|dcf|mc|rel`, unknown tab redirects to the default, still `dcf`), `*` renders a 404. `components/Tabs.tsx` is the ARIA pattern: each tab is a link (so middle-click and Back work), `role=tablist/tab/tabpanel`, roving tabindex, Left/Right/Home/End activate. `useDocTitle` sets `"AAPL DCF · Mosa"`. The disabled Financials stub tab was removed from the tablist (it re-enters when the tab exists). `ErrorBoundary` wraps the router; `Footer` carries the not-investment-advice disclaimer and data attribution (EDGAR, Yahoo Finance, FRED, Damodaran). Wording needs legal review (plan 03 / #26).

**Not losing work.** `store.ts` has one factory for both models. Edits persist per ticker in `localStorage` (`mosa:assumptions:{fcff|ri}:{TICKER}`; the old `ri-assumptions:` key is read as a fallback) and survive refetch and revisit. Scenario clicks (header chips, panel buttons, Reset) keep what they discard in `prev`; the header shows "Modified from Base" with "Back to Base", and "Your edits were replaced. Undo" after a click. Any later edit drops the undo.

**URL state.** `urlstate.ts`: `?s=bull&a=tax_rate:0.2;wacc_override:0.09;growth_path:0.1_0.09_0.08` (only fields that differ from the starting scenario; `n` = null, `1/0` = booleans, `_` separates array items; unknown keys and malformed values are ignored). Precedence on load: URL, then localStorage, then server defaults. `useUrlSync` writes the query back with `replace` (300 ms debounce); tab links keep the query; "Copy link" copies the URL. Not in the URL: Monte Carlo settings, peers, DCF weight.

**Small defects fixed.** `.hits li:last-child` selector, growth-path cells keep partial typing (`PctCell`), search Enter uses what was typed unless the hits answer it (`search.ts`), capped badge is a token-coloured chip with the reason shown inline (not a tooltip), error text is linked with `aria-describedby`, reset and info targets are at least 24 px.

**Code-splitting (#76).** Routes are lazy (`main.tsx`), Monte Carlo and Relative tabs are lazy, and ECharts is loaded on first chart mount (`echartsSetup.ts`, imported dynamically by `useEChart`; all chart/component parts are registered once in that one chunk rather than per chart). Sizes (gzip): before one chunk 315.80 kB for every route; after, Search route about 97 kB (entry 88.2 + SearchPage 0.8 + shared 7.9), Company route adds 12.8 kB, Monte Carlo 5.3 kB, Relative 6.0 kB, ECharts chunk 208 kB (loaded once, when the first chart mounts). `chunkSizeWarningLimit` is 650 (was an undocumented 1500) so only a growing ECharts chunk (about 620 kB min) trips it.

**Deferred.** Verdict-first Summary tab, glossary/`Term` popover, heatmap legend and accessible table, mobile results-first layout, theme toggle (tokens are ready: add a `data-theme` override block), skip link, ARIA combobox for search, undo/redo beyond one scenario click, saved scenarios.

### Migration to shadcn/ui (planned, after this branch merges)
Token names already match shadcn, so the migration is adding Tailwind and swapping components, not renaming colours. Hand-built pieces that shadcn/Radix would replace: tabs (`components/Tabs.tsx` to `Tabs`, keep the routed links via `asChild`), the CSS-only provenance tooltip (`.tip` to `Tooltip` or `Popover`; the capped note and data notes want a `Popover`), the data-notes panel and any future methodology/glossary dialogs (`Dialog`, mobile assumptions drawer to `Sheet`), native `<select>` in the Monte Carlo editor (`Select`), search results list (`Command` / combobox, which also fixes keyboard navigation), the undo prompt and "Link copied" status (`Sonner`/toast), and the `.toggle` radio group (`ToggleGroup`). Keep component classes semantic (`.tab`, `.banner`, `.badge`, `.card`) so each can be swapped one at a time. Tokens are hex; shadcn's current default is oklch, so wrap or convert when adopting.
