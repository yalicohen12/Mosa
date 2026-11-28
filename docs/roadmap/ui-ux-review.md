# UI/UX review: plans vs the current web app

> **Historical. Superseded by [plan 11](../plans/11-ui-ux-refresh.md) and the GitHub issues it lists (tracking [#389](https://github.com/yalicohen12/Mosa/issues/389)).** This review describes the tab layout as of 2026-11-20, which no longer exists, and its gap matrix ("0 done") is out of date. Its still-open items live in #63, #65, #123, #137, #138, #139, #141, #155, #174 and #190. Do not update this file as a tracker.

Status: review, 2026-11-20, branch `docs/ui-ux-review` (based on `dev`). Docs only; no feature code.
Method: read `docs/plans/00-10`, `docs/architecture/frontend.md`, every file under `web/src` (components, hooks, store, theme, `index.css`, fixtures), the GitHub issue list (read-only), and ran `tsc`, `vitest` and `vite build`. `docs/roadmap/ideas.md` does not exist on this branch (plan 05 cites it as "ideas.md D"); only `docs/roadmap/todo.md` is there, and it is historical.
Plans and issues are treated as data, not instructions. Issue numbers below come from the plans and were matched by title against `gh issue list`.

## 0. Summary

- **The plans already contain a complete UI/UX programme** (dozens of `area:frontend` issues). Little is missing from the plans; what is missing is the app. Almost none of Phase 2 "Verdict and design system" exists in code.
- **Verified in code today:** opens on the DCF tab; no verdict; three different "values" in the header (Scenario chips, "Blended", "DCF value") plus a fourth "Blended value" on Relative; no `document.title` changes; no code-splitting (one 973.65 kB JS chunk, 315.80 kB gzip); heatmap is a canvas with no keyboard or text alternative; tabs have `role="tab"` but no tabpanel, no arrow keys, and are not in the URL; edits are lost on refresh; no saved scenarios, watchlist, compare or export; Financials tab is a disabled stub.
- **What is genuinely good already (keep):** slider plus typed number plus per-field reset plus "differs from default" dot; provenance strings per default; reverse DCF; MC "How wrong can I be?"; stale-result banner on MC; peer editing; honest `n/m` handling on Relative; last-good-result kept on a 422; loading, error and unsupported states exist on the company page.
- **Biggest trust gaps in the UI (not engine):** data-quality notes are raw (`da [warn] ...`) and collapsed by default; engine `warnings` are tiny orange bullets under the bridge; the `capped` badge is unexplained; the "TV 82%" badge has a title tooltip only; units and jargon (FCFF, NWC, SBC, RONIC, ω, Ke, TTM) are unexplained.
- **Check results (this worktree, `dev` tip):** `tsc --noEmit` clean; `vitest` 5 files / 20 tests pass; `vite build` OK, `dist/assets/index-*.js` **973.65 kB (315.80 kB gzip)**, CSS 12.08 kB (3.32 kB gzip). `vite.config.ts` sets `chunkSizeWarningLimit: 1500`, which hides the size warning. Plan 07 measured 941 kB, so it has grown ~3% since. The plan 00 budget is at most 250 kB gzip on the Search route; we are 26% over, on every route.

## 1. UI/UX items extracted from the plans

Legend for "Today": **Done** = exists and works as the plan intends; **Partial** = something exists; **Missing** = no code; **Blocked** = depends on backend, persistence or a decision. Plan refs: 01 product, 05 design/UX, 06 motion, 07 web platform, 09 bugs, 10 features. Phase numbers are the master-plan phases (P0 unblock, 1 trust, 2 verdict and design system, 3 memory, 4 reach, 5 depth, 6 hosted).

### 1.1 Trust and clarity

| Item | Plan / phase | Issue | Today |
|---|---|---|---|
| One canonical Mosa value range, used everywhere | 01 N2 / P2 | #11 | Missing (4 values on screen) |
| Rename the two different "Blended" values | 05 C4 / P2 | #52 | Missing (`Results.tsx:34`, `Relative.tsx` BlendCard) |
| Verdict hero on a Summary tab, default tab | 01 N3, 05 6.2 / P2 | #55 | Missing (default is `dcf`) |
| Market-implied story in words | 01 N4 / P1 | #12 | Missing (reverse DCF is a numeric table) |
| Fix reverse-DCF Δ colouring (red/green reads bearish as good) | 05, 09 / P2 | #51 | Missing (`up`/`down` classes on Δ) |
| Valuation vs direction vs error colour semantics | 05 / P2 | #50 | Missing (single `--pos`/`--neg`) |
| Data-quality notes into header badge, plain language | 05 2.3, 8.5 / P2 | #141 | Partial (collapsed `<details>`, raw field ids) |
| Glossary and plain-language narrative modules | 05 8.1-8.3 / P2 | #56 | Missing |
| Accessible `Term` popover replacing CSS tooltip | 05, 07 / P2 | #54 | Missing (`.tip` hover/focus `::after`) |
| Explain mode for valuation concepts | 10 / P2 | #130 | Missing |
| In-app Methodology page, each output linked to its formula | 01 / P2 | #22 | Missing |
| Not-investment-advice disclaimer and methodology | 03 / P0 | #26 | Missing (no footer anywhere) |
| Data-source licence footer and attribution | 03 / P0 | #18 | Missing |
| Data-freshness strip and Refresh action | 01 N6 / P3 | #13 | Partial (`as of` date in header; no refresh) |
| Provenance tree (XBRL accession, filing links) | 10 / P5 | #107 | Partial (one-line provenance strings per slider) |
| "What would change my mind" sentences from MC breakevens | 10 / P5 | #99 | Partial (`Breakeven` list exists, not phrased as decisions) |
| One-control uncertainty mode for Monte Carlo | 10 / P5 | #123 | Missing (full per-variable distribution editor) |
| Show EPV and growth premium in price | 10 / P5 | #87 | Missing |
| Base-rate percentile strips under sliders | 10 / P5 | #104 | Missing |
| Assumption challenger / NL scenarios (LLM) | 10 / P5 | #115, #114, #113 | Missing, gated by decision |
| MoS policy with buy/hold/trim verdict | 10 / P5 | #112 | Missing |

### 1.2 Core workflow

| Item | Plan / phase | Issue | Today |
|---|---|---|---|
| Keep custom edits across refetch / revisit | 09 B3 / P1 | #92 | Missing (store resets in `init`; RI is persisted in localStorage, FCFF is not) |
| Scenario chips undoable instead of wiping edits | 09 B2 / P1 | #91 | Missing (`applyScenario` overwrites) |
| URL state: tab, scenario, assumption diff | 01 N5, 05 5.2, 07 7 / P3 | #97 | Missing |
| Tabs addressable by URL, ARIA tabs | 07 8.1 / P2 | #79 | Missing |
| Undo/redo for assumption edits | 09 3.2 / P3 | #143 | Missing |
| Changed-fields summary and per-field reset | 09 3.3 / P3 | #174 | Partial (per-field dot and reset exist; no summary) |
| Saved scenarios, snapshots, watchlists (API) | 04, 10 / P3 | #46, #44, #45 | Missing; Blocked on ADR 012 (#14) |
| Watchlist with new-filing badges | 01 / P3 | #16 | Missing; Blocked on #46 |
| Watchlist table and mobile cards design | 05 6.6 / P3 | #189 | Missing |
| Compare view, 2-4 tickers | 05 6.7 / P2 | #142 | Missing (no persistence needed) |
| Re-run snapshot on current data and attribute change | 01 / P3 | #15 | Missing; Blocked on #46 |
| `.mosa.json` export/import | 01, 10 / P3 | #23 | Missing |
| Share card PNG/SVG | 03 / P4 | #24 | Missing |
| Excel export with live formulas / XLSX / Markdown+Obsidian | 10 / P1, P3, P2 | #117, #184, #179 | Missing |
| Immutable share snapshots, OG images, embeds | 03 / P6 | #30, #128 | Missing, gated |
| Command palette (⌘K), shortcuts | 06 13 / P1 | #73 | Missing |
| Search combobox with sector/support hints | 05 2.1 / P2 | #140 | Missing |
| Search Enter goes to stale first hit | 09 B4 / P1 | #93 | Missing (bug present: `data?.[0]` vs typed text) |
| Small company-page polish (title, recents, default tab, pick notice) | 09 / P3 | #197 | Missing |
| Enable Financials tab (annual/quarterly/TTM) | 10 3.1 / P5 | #106 | Missing (disabled stub) |
| Quality tab (Piotroski, Altman, Beneish) | 10 / P5 | #105 | Missing |
| Decision journal, thesis pinning, earnings review | 10 / P5 | #116, #124, #178 | Missing |

### 1.3 Charts and visual polish

| Item | Plan / phase | Issue | Today |
|---|---|---|---|
| Design tokens, contrast-safe light/dark palettes | 05 4.1 / P2 | #49 | Partial (CSS vars exist, not contrast-safe; no toggle) |
| Number typography: true minus, grouping, tabular | 06 4 / P2 | #65 | Partial (`tabular-nums` yes; `$-5.00`, no minus sign) |
| Money formatting of negatives, -0, B-to-T | 09 B15 / P2 | #173 | Missing |
| Heatmap legend, centred ramp, label contrast | 05, 07 / P2 | #53 | Missing (`visualMap.show:false`, no legend) |
| Accessible heatmap as button table | 07 8.3 / P2 | #78 | Missing (canvas only) |
| Heatmap click-to-apply for all axes | 09 / P3 | #119 | Partial (only wacc x g / Ke x ROE) |
| Draggable 2D heatmap pad | 06 10 / P3 | #145 | Missing |
| ECharts theme, `ChartFrame` with table view, aria decals | 05 7, 07 8.3 / P2 | #60 | Missing (`role=img` + `aria-label` only) |
| Incremental chart updates, merge mode | 06 6, 07 / P2-P3 | #71, #149 | Missing (`setOption(option, true)` replaces) |
| Animated numbers, MoS gauge, sticky condensing verdict bar | 06 5-7 / P2 | #64, #68, #67 | Missing |
| Monte Carlo as odds-first story | 05 6.4 / P3 | #137 | Partial (headline P(value>price) already prominent) |
| MC scrub/CDF readout, price-vs-value zoom/scrub | 06 10 / P3 | #144, #146 | Missing |
| Relative tab: grouped football field, in-cell bullets | 05 6.5 / P3 | #138 | Missing |
| Link tornado bars to their DCF slider | 06 / P3 | #190 | Missing |
| DCF workspace on key drivers and decision outputs | 05 6.3 / P2 | #57 | Missing (21 sliders in 4 open sections) |
| Valuation waterfall; ROIC vs WACC; ROIC tree | 05, 10 / P3-P5 | #165, #118 | Missing |
| Per-field value gradient; local WACC/g estimates while dragging | 06 3.3 / P3 | #70, #69 | Missing |
| Stop dimming the results column while pending | 06 3.6 / P2 | #63 | Missing (`.stale { opacity: .6 }`) |
| Header DCF value dims when inputs rejected | 09 B6 / P2 | #95 | Missing |
| Skeletons, actionable empty/error/unsupported states | 05 9 / P2 | #139 | Partial (see 2.4) |
| View transitions, keep visited tabs mounted | 07 7 / P4 | #192 | Missing |
| `light-dark()`/`color-mix` tokens | 07 10 / P4 | #191 | Partial (`color-mix` used in 3 places) |

### 1.4 Mobile and accessibility

| Item | Plan / phase | Issue | Today |
|---|---|---|---|
| Mobile results-first with sticky bar and bottom sheet | 05 6.8, 06 8.4 / P2 | #58 | Missing (panel stacks first) |
| Container queries and sticky live-value bar | 07 10 / P3 | #155 | Missing |
| Target sizes, slider value text, table scope, status | 05 3, 07 8 / P2 | #59 | Partial (`scope` on forecast; rest missing) |
| Shared `NumberField`: draft text, signed input, `aria-valuetext` | 07 9 / P3 | #153 | Partial (`SliderField` has draft text; growth path, MC, peers do not) |
| Colour contrast failures and forced-colors | 05 3 / P3 | #152 | Missing |
| Reduced motion, transparency, high-contrast fallbacks | 06 14 / P2 | #66 | Missing (no `prefers-reduced-motion` rule; only a 0.15 s opacity transition and a spinner) |
| Announcements and `aria-describedby` on field errors | 07 8.2 / P2 | #80 | Partial (`role=alert` on errors; no `aria-describedby`) |
| Keyboard navigation (search results, tabs, heatmap) | 09 3.4 / P3 | #175 | Missing |
| Respect OS text scale (drop 15px root, em breakpoints) | 07 8.5 / P3 | #151 | Missing (`font-size: 15px` on `:root`, `px` media queries) |
| Per-page `<title>` | 05 3 / P2 | in #79 | Missing |
| Offline / PWA | 07 13 / P4 | #193 | Missing (do last) |

### 1.5 Performance

| Item | Plan / phase | Issue | Today |
|---|---|---|---|
| Code-split routes and tabs, per-chart ECharts parts | 07 4 / P2 | #76 | Missing (no `lazy`); parts are registered centrally in `theme.ts`, but the single chunk includes all |
| Replace trailing debounce with one-in-flight coalescer | 06 3.2 / P0 | #5 | Missing (`useDebouncedValue(a, 150)`) |
| Skip reverse DCF while dragging | 06 3.4 / P2 | #62 | Missing (API) |
| Cut slider re-render fan-out, INP instrumentation | 07 5 / P2 | #77 | Missing (whole results column re-renders; `JSON.stringify` keys per render) |
| Relative blend computed locally on weight change | 07 5.3 / P2 | #72 | Missing (refetch, 300 ms debounce) |
| Prefetch company data/chunk on hover | 07 7 / P3 | #154 | Missing |
| Instrument cold/warm time to first value | 01 / P3 | #122 | Missing |
| Immutable hashed assets, gzip/brotli | 07 3 / P0 | #74, #75 | Backend; not verified here |
| Fixtures self-consistent, state fixtures | 05 / P2 | #61 | Partial (4 fixture files are single-line JSON; `valuation.json` lacks fields the live API returns, per plan 09 B16 / #37) |

## 2. Audit of the current UI

### 2.1 Verified UX problems (each reproducible by reading the code)

| # | Problem | Evidence | Severity | Plan issue |
|---|---|---|---|---|
| U1 | **No verdict.** Header shows `Upside` and `Margin of safety` as two signed percentages with different denominators; no sentence, no range bar. Colour appears only beyond ±15% (`upsideClass`); between ±15% there is no signal at all, no "fair" state. | `Results.tsx:38-44`, `format.ts:19-21` | High | #55, #11 |
| U2 | **Four "values" for one stock**: Bear/Base/Bull chips, "Blended" chip (probability-weighted scenarios), "DCF value" tile, and on Relative a different "Blended value" (DCF x w + multiples). Same word, two meanings. | `Results.tsx:31-44`, `Relative.tsx` BlendCard | High | #52, #11 |
| U3 | **Default tab is DCF**, a wall of 21 sliders. First-time user lands in the assumptions, not the answer. | `Pages.tsx` `useState<Tab>('dcf')` (x2) | High | #55 |
| U4 | **Edits are ephemeral.** FCFF assumptions live only in zustand; `init` resets on ticker change and refetch. Reload loses everything. (RI assumptions persist per ticker; inconsistent between the two models.) | `store.ts:21-32` vs `:67-88` | High | #92, #97 |
| U5 | **Scenario chips and Bear/Base/Bull buttons silently overwrite custom edits**, no confirmation or undo. | `store.ts` `applyScenario` | High | #91, #143 |
| U6 | **Data-quality is under-surfaced and jargon-heavy.** Collapsed `<details>`; list items render `field` ids (`nwc`, `leases`) with `[warn]`; no link to the number it affects. Info-only notes still show a banner. Duplicated inline in `ReadyCompany` and again in the `DataQuality` function used by `RICompany`. | `Pages.tsx:60-66`, `:121-126` | High | #141 |
| U7 | **Engine warnings are visually minor.** `r.warnings` render as a small orange list at the bottom of the bridge card (below the fold on desktop), and in MC at the page bottom. Contrast of `--warn` (#b7791f) on white is 3.6:1 and 3.2:1 on its own banner background (computed; AA needs 4.5:1). | `Results.tsx:77`, `MonteCarlo.tsx` end | High | #141, #152 |
| U8 | **`capped` badge is unexplained.** It appears when provenance text contains "clamped"; it says "capped" with `cursor: help` and a native `title` (invisible on touch and keyboard). Hard-coded colours `#f5a623` on `#f5a62333`, no tokens, 1.8:1 on a white card, computed. A capped WACC or growth default means the model hit a guardrail, which is exactly what a user must see. | `SliderField.tsx:42`, `index.css:158` | High | #54, #152 |
| U9 | **Provenance is hover-only.** The `i` tip is a 16 px circle, tooltip is a CSS `::after` 220 px wide inside a `position: sticky; overflow-y: auto` panel, so it clips at the panel edge on the right/left. Not usable on touch. | `index.css` `.tip`, `.panel` | High | #54 |
| U10 | **Units: mostly present, with gaps.** Fine: `%` suffix, `x`, "USD millions" in headings. Gaps: `$`/`%` axis units on heatmap labels (`$123`, no `/share`), "Δ NWC % of revenue change" and "Capex % revenue" unexplained, MC "Std dev" of a percent input has no "pt" unit, "pt" in reverse-DCF Δ is percentage points but not spelled out. "Draws" and "Seed" have no explanation. | `AssumptionPanel.tsx`, `MonteCarlo.tsx` | Med | #56 |
| U11 | **Jargon without help.** FCFF, WACC, NWC, SBC, TTM, RONIC, ω (persistence), Ke, ROTCE, "n/m", "TV share", "P5/P50/P95", "iso" in the UI with no glossary. Only `.tip` is provenance, never definitions. | all components | High | #56, #130 |
| U12 | **Tabs are not real tabs and not in the URL.** `role="tab"` buttons without `role=tabpanel`, `aria-controls`, roving tabindex or arrow keys; tab state is local `useState`, so Back, refresh, share all lose it. `Financials` is a permanent disabled tab with a hover title that does not show on touch. | `Pages.tsx:87-92`, `:131-135` | High | #79, #106 |
| U13 | **Heatmap is canvas-only.** No keyboard, no text alternative beyond `aria-label`, no legend, `visualMap.show:false`; cell label `$123` colour is `t.text` on a diverging red-surface-green ramp (label contrast fails per plan 05). Click applies WACC and g only; no hint that clicking changes your assumptions and flips the scenario to Custom. | `SensitivityHeatmap.tsx` | High | #78, #53, #119 |
| U14 | **Charts lack legends or direct labels in places.** Price-vs-value: markLine labels `Bull/Base/Bear/Your DCF` overlap at narrow widths and at close values; no tooltip showing values for the lines. Tornado: green/red mean "input low/high", unlabeled; colours also used for good/bad elsewhere. Histogram: bars below price are red, others teal, with the explanation only in the `<h3>` muted subtitle. RI history chart: dual axis with dashed vs solid explained only in a subtitle. | `PriceValueChart.tsx`, `MonteCarlo.tsx`, `RI.tsx` | Med | #60, #137 |
| U15 | **Colour semantics overloaded.** `--pos/--neg` = upside, tornado direction, reverse-DCF Δ (where green means the market expects more than you, i.e. bearish), histogram below/above price. Red/green only, so colour-blind users lose it; Δ has ▲▼ but upside numbers have no icon or text beyond the sign. | `Results.tsx:117`, `MonteCarlo.tsx` | High | #50, #51, #49 |
| U16 | **Information density.** DCF tab, desktop: 21 controls open at once, then chart, bridge, a 13-row by 14-column forecast table, reverse DCF, heatmap, in one scroll. No "key drivers" vs "advanced" split. The forecast table has no total/shape cue; history columns only for 3 rows. | `AssumptionPanel.tsx`, `Results.tsx` | Med | #57 |
| U17 | **MC tab opens with a 6-variable distribution editor**, each with 6 numeric inputs plus a correlation editor, before any result on narrow screens. "Draws" and "Seed" are shown to every user. | `MonteCarlo.tsx` `VarRow` | Med | #123, #137, #58 |
| U18 | **Loading states:** Company page has a spinner ("first load can take a few seconds"), Relative page tells the truth about the ~10 s peer calculation (good), MC spinner exists. No skeletons; layout jumps when cards arrive; results are dimmed to 60% opacity on every keystroke (`.stale`), which makes the number you are reading harder to read at the moment you change it. | `index.css:61`, `Pages.tsx` | Med | #63, #139 |
| U19 | **Error states:** company 404/other errors and the Retry button exist, `422` message is shown as "Input rejected, showing last valid result" (but the header tile keeps showing the old DCF value with no dimming, so it looks live; plan 09 B6). Error copy is raw `error.message`; unsupported company shows `reason` text only with no next step ("try these supported tickers"). No React error boundary: a render exception blanks the page. Unknown routes render the Search page with no message. | `Pages.tsx`, `main.tsx` | Med | #94, #95, #139 |
| U20 | **Empty states:** Search shows "No matches" only; Recent chips are the only first-run help. No example tickers, no "how it works", no hint which tickers are supported (financials, REITs, foreign filers are unsupported). | `Pages.tsx:20-39` | Med | #140, #139 |
| U21 | **Search is not a combobox.** Plain `<input type=search>` plus `<ul>`; no `role=combobox/listbox`, no arrow keys, results not announced. Enter navigates to the *first hit of the last debounced query*, not what the user typed (stale-hit bug). `autoFocus` steals focus on load (acceptable on a one-input page). | `Pages.tsx:25-31` | Med | #140, #93 |
| U22 | **Accessibility basics:** document `<title>` is always "Mosa"; no skip link; no `<main>` on the company page (a `div.shell`); heading levels skip (`h1` then `h3`); no focus management on tab or route change; targets: reset `↺` button has `padding: 0 .35rem` (about 18 px), tip 16 px; `<input type=number>` for growth path coerces partial typing to 0 (`+e.target.value \|\| 0`) so "-" cannot be typed; no `aria-valuetext` on ranges (values read as raw decimals e.g. `0.075`). Input borders are 1.4:1 on white and 1.3:1 on the page background (`--border` #dedbd2; AA non-text needs 3:1); `--pos` text is 4.0:1 on white (fails 4.5:1); muted text #6a6f75 on #f6f5f1 is 4.6:1 (passes, but small at `.85em`). All computed from the hex values. | `index.css`, `AssumptionPanel.tsx` | High | #59, #80, #152, #153 |
| U23 | **Mobile (below 1100 px, one breakpoint):** `.dcf` collapses to one column with the panel *first*, `position: static`, so the 21 sliders come before any number. The header tile and scenario chips are in the header and scroll away; tab bar scrolls horizontally (`Financials` clipped). Forecast table (`white-space: nowrap`, sticky first column) works by scrolling horizontally. Heatmap 360 px tall and 9 columns with `$` labels is cramped at 390 px. No `<meta name=theme-color>`/touch-specific handling; range inputs at the default browser size. | `index.css:62-66` | High | #58, #155 |
| U24 | **No theme control**, only `prefers-color-scheme`. Charts re-read tokens on OS change, but there is no manual toggle and no `color-scheme` meta; user cannot override a dark OS for a printed or screenshotted result. | `theme.ts`, `index.css` | Low | #49, #191 |
| U25 | **Share/export: none.** No copy-link, no PNG, no `.mosa.json`, no CSV/XLSX, no print stylesheet. The only way to share a valuation is a screenshot of a page whose state (assumptions) is not in the URL. | grep: no `navigator.share`, `Blob`, `print` | High | #97, #23, #24, #117 |
| U26 | **No disclaimer or attribution anywhere.** Plan 03 treats this as a P0 before sharing. | `index.html`, all pages | High | #26, #18 |
| U27 | **Perf in the interaction loop:** each `input` event updates zustand and triggers a re-render of the whole `ReadyCompany` tree (header, bridge, 13x14 forecast table, charts) plus two `JSON.stringify(a)` per render for query keys; debounce 150 ms then network. The slider is therefore not "live" in the sense plan 06 targets. | `hooks.ts`, `Pages.tsx` | Med | #5, #77, #62 |
| U28 | **Bundle:** 973.65 kB (315.80 kB gzip) single chunk loaded by `/`, which uses none of ECharts. React-router, TanStack Query and ECharts are all in the entry. Build warning silenced by `chunkSizeWarningLimit: 1500`. | `vite.config.ts`, build output | Med | #76 |
| U29 | **Small defects found while reading:** CSS selector typo `.results li:last-child` should be `.hits li:last-child` (last search hit has a stray bottom border); `fmtUsd(-5)` renders `$-5.00`; `fmtBig` shows "-$1.2B" (inconsistent with parenthesised negatives in `fmtM`); `.growth-path` has hard-coded `12px` and `#888` instead of tokens; `.chip.static` "Blended" looks like a button but is not; `title=` used for key information in several places (n/m, TV badge, capped, reset). | `index.css`, `format.ts` | Low | #173, #65, #197 |

### 2.2 How data-quality and provenance are surfaced today

```
Header ──┬─ "as of 2026-11-19" (muted line)             <- only freshness signal
         └─ TV badge "TV 82%" when >75%  (title tooltip)

Banner ── <details> "Data quality: 2 notes (warn)"       <- collapsed, raw ids
            nwc [warn] Working-capital tags fell back to balance-sheet deltas for FY2021
            leases [info] Operating lease liabilities taken from latest 10-Q

DCF panel ─ per-slider "i" (CSS tooltip) = default_provenance string
            "capped" badge if provenance contains "clamped"       <- unexplained

Bridge card ─ r.warnings as bullets (bottom)                      <- engine warnings
Relative ──── badges "D&A partial" on EV/EBITDA only; peers carry a "D&A" badge, title only
```

Problems: four separate mechanisms, none linked to the number they affect; severity is expressed in colour and a bracketed word; no "what to do"; critical notes are not blocking; provenance cannot be reached by keyboard-only touch users except via focus on a 16 px circle.

### 2.3 Scenario UX today

- Two scenario controls (header chips and panel buttons) with different labels: header chips show *values* ("Bear $100"), panel buttons show names. Both call `applyScenario`.
- "Custom" is a disabled toggle that appears active once any field is edited; no hint of *what* changed from which scenario (only per-field dot and `↺`).
- Per-field "default" is the last-applied scenario's value (`origin`), so after clicking Bull, the "default" dot is relative to Bull, not to Base. That is confusing (`store.ts` `resetField`).
- Scenario probabilities are fixed and invisible ("Blended" = probability-weighted, weights not shown; #88 would make them editable).
- No save, name, compare or restore of custom scenarios.

### 2.4 State coverage (loading / empty / error / stale)

| Screen | Loading | Empty | Error | Stale / pending |
|---|---|---|---|---|
| Search | spinner only on hits via `aria-busy` (no visual) | "No matches"; recents | `banner critical`, no retry | n/a |
| Company | spinner + text | n/a | 404 vs generic, Retry | n/a |
| Unsupported | n/a | `reason` text, no suggestions | n/a | n/a |
| DCF | "Computing..." only before first result | n/a | "Input rejected..." banner; header keeps old value | `opacity .6` on whole column |
| Sensitivity | none (card renders empty canvas) | none | "Sensitivity unavailable" | `.stale` on card |
| Monte Carlo | spinner text | n/a | `Simulation failed` + keeps last result | stale banner (good), `.stale` while busy |
| Relative | spinner + "~10 s" (good) | `unsupported` banner | banner + Retry | `.stale` |
| Whole app | no error boundary, no 404 route, no offline message | | | |

### 2.5 Mobile snapshot (390 px, derived from CSS and DOM order)

```
+----------------------+
| < Search             |
| AAPL Apple Inc.      |   header: name, price
| Bear Base Bull Blend |   chips wrap to 2 rows
| DCF  Upside   MoS    |   tile
| [Data quality ...]   |
| Overview DCF MC Rel F|   scrolls sideways, Financials clipped
|----------------------|
| ASSUMPTIONS          |   <- panel FIRST, ~1,400 px of sliders (plan 05 measure)
| Growth ...           |
| ...                  |
|----------------------|
| Price vs value chart |   results only after the sliders
| Bridge, forecast ... |
+----------------------+
```

## 3. Gap matrix: plan item -> app status

Counted from the tables in section 1 (rows, not issues; a few rows bundle several issues).

| Area | Done | Partial | Missing |
|---|---|---|---|
| Trust and clarity | 0 | 5 | 15 |
| Core workflow | 0 | 1 | 21 (several blocked on persistence / ADR 012) |
| Charts and polish | 0 | 6 | 17 |
| Mobile and accessibility | 0 | 4 | 7 |
| Performance | 0 | 1 | 8 |

Reading: the app is a competent first version that the plans correctly call "engine ahead of product". Nothing in Phase 2 has shipped; the `web/src/ui/` component folder that plan 05 4.4 proposes does not exist.

## 4. Proposed UI/UX backlog

Priorities are for the UI only and deliberately re-rank some plan issues. Effort: S = under 1 day, M = 1-3 days, L = a week or more. "Dep" lists a prerequisite. All items already have issues unless marked **NEW**.

### 4.1 Trust and clarity

| Pri | Item | Effort | Issue | Dep / note |
|---|---|---|---|---|
| P0 | **One canonical value and honest labels.** Rename the two "Blended" values; state in one line which number is "the" value (decision Q1) | S | #52, #11 | Q1 |
| P0 | **Surface data-quality and warnings where the number is.** Header badge `2 data notes` + popover with plain-language messages; `warn`/`critical` also as inline marker next to the affected slider or bridge row; stop showing info-level as a banner; merge the two duplicated components | S | #141 | |
| P0 | **Disclaimer + data attribution footer** | S | #26, #18 | legal wording |
| P0 | **Make `capped` a real, accessible chip**: tokens, text "Capped at 25%: default hit the guardrail", reachable by keyboard and touch (via `Term` popover) | S | #54, #152 | **NEW** if not covered by #54; add acceptance criterion |
| P1 | **Verdict hero on Summary tab, default tab** (range bar bear-base-bull vs price, one sentence, MoS gauge later) | M | #55, #12 | Q1, Q2 |
| P1 | **Glossary + `<Term>` popover + plain-language data notes** (25 entries: WACC, FCFF, NWC, SBC, TTM, TV share, P5-P95, etc.) | M | #56, #54, #130 | |
| P1 | **Methodology page** linking output to formula, reused by popovers | M | #22 | |
| P1 | **Market-implied story in words** under the verdict ("The price implies 9% growth for 5 years; your base case is 7%") | S | #12, #99 | |
| P2 | One-control uncertainty mode for MC (Low/Med/High) with the editor as "Advanced" | S | #123 | |
| P2 | Provenance tree to filing (accession, link to SEC page) | M | #107 | backend |
| P2 | Base-rate strips under sliders | M | #104 | #103 |

### 4.2 Core workflow

| Pri | Item | Effort | Issue | Dep / note |
|---|---|---|---|---|
| P0 | **Stop losing edits**: keep custom assumptions across refetch and ticker revisit; make chip clicks undoable (toast "Reverted to Base. Undo") | S-M | #92, #91 | |
| P1 | **URL state**: tab as route (`/c/AAPL/dcf`), scenario and non-default assumptions in query; copy-link button | M | #79, #97 | unlocks share, back button |
| P1 | **Search combobox** (arrow keys, supported-ticker hints, stale-Enter fix) + first-run empty state with example tickers | S | #140, #93, #139 | needs `supported` flag from API |
| P1 | **Changed-fields summary** ("5 changes vs Base") with per-field reset and Reset all; undo/redo | S | #174, #143 | |
| P1 | **Compare view** (2-4 tickers on value/price axis, uses fixtures-free API, no persistence) | M | #142 | after verdict hero defines the card |
| P2 | **Saved scenarios** (named, per ticker; first as `localStorage`, later `mosa.db`) | M | #46 | **Q3** |
| P2 | **Watchlist table + mobile cards** (verdict token, MoS, freshness) | M | #16, #189 | #46 / ADR 012 |
| P2 | `.mosa.json` export/import + Markdown export | S | #23, #179 | |
| P2 | Excel export with live formulas | M | #117 | |
| P2 | ⌘K palette and shortcuts | M | #73 | after URL state |
| P3 | Share card PNG; hosted share pages; embeds | M | #24, #30, #128 | gated by plan 03 |
| P3 | Enable Financials tab; Quality tab | M | #106, #105 | backend |

### 4.3 Charts and visual polish

| Pri | Item | Effort | Issue | Dep / note |
|---|---|---|---|---|
| P0 | **Tokens, contrast-safe palette, valuation/direction/error semantics, fix reverse-DCF colour** | S | #49, #50, #51, #152 | prerequisite for everything visual |
| P1 | **Heatmap legend, centred ramp, label contrast, then accessible button table** | S + M | #53, #78 | keeps click-to-apply |
| P1 | **ChartFrame**: shared theme, legend/direct labels, "View as table", `aria` decals | M | #60 | |
| P1 | **Stop dimming results while pending**; show a small inline "updating" mark; dim header only on rejected inputs | S | #63, #95 | |
| P1 | Number typography: true minus, grouping, negative money, `Intl` formatter | S | #65, #173 | |
| P2 | DCF workspace: Key drivers (growth, margin, WACC, g) open; everything else collapsed under "Advanced" | M | #57 | |
| P2 | Redesign MC as odds-first story; histogram on value axis with off-scale price marker; neutral tornado with slider link | M | #137, #190 | |
| P2 | Relative: grouped football field, in-cell bullets | M | #138 | |
| P2 | Spring numbers, MoS gauge, sticky condensing verdict bar | M | #64, #68, #67 | |
| P3 | Incremental chart updates; scrub/zoom; draggable heatmap pad; view transitions | M | #71, #149, #144, #146, #145, #192 | |

### 4.4 Mobile and accessibility

| Pri | Item | Effort | Issue | Dep / note |
|---|---|---|---|---|
| P0 | **A11y quick wins**: per-page `<title>`, skip link, `<main>`, heading order, target size 24 px, `aria-valuetext`, `aria-describedby` for errors, fix growth-path input (`-` and empty) | S | #59, #80, #150 | |
| P0 | **Real tabs**: ARIA pattern (tabpanel, roving tabindex, arrow keys), routed | M | #79 | pairs with URL state |
| P1 | **Mobile results-first**: sticky result bar, assumptions in a bottom sheet / drawer, results first in DOM order | M | #58, #155 | after verdict hero |
| P1 | Reduced-motion / transparency / forced-colors fallbacks | S | #66, #152 | |
| P2 | Shared `NumberField` (draft text, signed input, units) used by slider, growth path, MC, peers | S | #153 | |
| P2 | Keyboard: search list, heatmap, tornado | S | #175 | |
| P3 | Respect OS text scale: `em` breakpoints, rem chart fonts | M | #151 | |
| P3 | Offline / PWA | L | #193 | last |

### 4.5 Performance

| Pri | Item | Effort | Issue | Dep / note |
|---|---|---|---|---|
| P0 | **One-in-flight coalescer** instead of trailing debounce | S | #5 | this is the "live" loop |
| P1 | **Code-split**: `React.lazy` per route and per tab, import ECharts parts per chart; bundle budget in CI; remove `chunkSizeWarningLimit: 1500` or lower it to 500 | M | #76 | target <= 250 kB gzip on `/` |
| P1 | Cut slider re-render fan-out (split store slices, `memo` for forecast table, stable query keys) and add INP measure | M | #77 | |
| P1 | Relative blend computed locally | S | #72 | |
| P2 | Skip reverse DCF during drag (API) | S | #62 | backend |
| P2 | Prefetch on search-hit hover; instrument time to first value | S | #154, #122 | |
| P3 | Incremental ECharts updates | S | #149 | |

## 5. Wireframes

### 5.1 Summary tab (verdict hero), desktop and mobile (#55, #58, #67)

```
+--------------------------------------------------------------------------+
| AAPL  Apple Inc.            $270.40      2 data notes (i)   as of 19 Nov |
+--------------------------------------------------------------------------+
| [Summary] [DCF] [Risk: Monte Carlo] [Peers] [Financials]     [Copy link] |
+--------------------------------------------------------------------------+
|  OVERVALUED          Mosa value $147  (range $100 - $207)                |
|  Price is 45% above  |----[bear====base====bull]---------|P|--> $         |
|  the base value      Margin of safety: -84%    P(value > price): 4%      |
|                                                                          |
|  The price implies 9.2% growth for 10 years; your base case is 7.0%.     |
|  [Open DCF]  [What would change my mind]  [Save scenario]                |
+--------------------------------------------------------------------------+
| Scenarios: ( ) Bear $100  (*) Base $147  ( ) Bull $207   5 changes [Undo]|
+--------------------------------------------------------------------------+
| Price vs value chart                      | Football field (compact)     |
+--------------------------------------------------------------------------+

Mobile (390 px):
+--------------------+
| AAPL  $270.40  (i) |  <- sticky bar: value, verdict chip, MoS
| OVERVALUED $147    |
| [range bar]        |
| price implies ...  |
| Summary|DCF|Risk.. |
| ...results...      |
| [ Assumptions v ]  |  <- bottom sheet opens the sliders
+--------------------+
```

### 5.2 Data-quality popover (#141)

```
 2 data notes (i)  ->  +---------------------------------------------+
                       | ! Working capital (FY2021)         warn     |
                       |   Estimated from balance-sheet changes,     |
                       |   not filing tags. Affects: NWC % of rev.   |
                       |   [Go to field]                             |
                       | i Leases                           info     |
                       |   Taken from the latest 10-Q.               |
                       | Source: SEC EDGAR, filed 2026-10-31 (link)  |
                       +---------------------------------------------+
```

### 5.3 Saved scenarios and compare (#46, #142)

```
Scenarios  [Base v]  [Bull] [Bear] [Custom: "Cloud margin push" *]   [Save as...]
                                   changed: growth y1 +2pt, margin tgt +3pt  [Reset]

Compare  AAPL | MSFT | GOOGL                       value / price
          0.55x   0.82x    1.10x
          [|--P--|====]   [===|P|==]  ...       (bar = bear-bull, | = price)
```

## 6. First three things to do

1. **A11y/semantics/trust foundation as one S-sized PR set: tokens (#49, #50, #51, #152), rename "Blended" (#52), data-quality badge and warnings (#141), per-page title and real tabs (#79/#59), disclaimer (#26).** Why first: all S effort, no backend, no product decision except Q1 wording; every later visual item (verdict hero, heatmap, charts) needs the tokens; it fixes the confusing and legally exposed parts of the page that exist now.
2. **Stop losing the user's work (#92, #91, then URL state #79/#97).** Why second: edits are the product ("user-adjustable assumptions"); today a refresh or a Bear click wipes them. URL state makes the app shareable with no backend, unlocks Back, links and later saved scenarios, and is the cheapest form of "memory". Undoable chips plus a changed-fields summary (#174) belong with it.
3. **Verdict-first Summary tab as default, with canonical value (#11, #55, #12), then code-splitting (#76) in the same sprint.** Why third: it is the highest-impact change for the "is it cheap?" question, but depends on Q1 and on tokens from item 1; pair it with the bundle work because adding a tab is the moment to lazy-load tabs and ECharts parts, which also lowers first-load cost.

Mobile results-first (#58) is the next item after these; it reuses the verdict card and sticky bar. Compare (#142) and watchlist (#16, #189) wait for the card design and for ADR 012.

Not recommended yet: LLM features, hosted share pages, PWA/offline, motion polish (springs, view transitions), draggable heatmap. They add surface before the basics above are in place.

## 7. Decisions needed from the product owners

| # | Question | Options | Recommendation |
|---|---|---|---|
| Q1 | What is "the Mosa value" shown in the hero (#11)? | (a) Base-case DCF; (b) probability-weighted scenario blend; (c) DCF + multiples blend; (d) a range (bear-bull) with base as marker | (d) with base as the marker; show the multiples blend only on Peers under its own name |
| Q2 | What thresholds define Undervalued / Fair / Overvalued? Today colour only changes at +-15% and there is no "fair" state | (a) fixed +-15% of price; (b) required margin of safety per user setting (#112); (c) tied to the Uncertainty Grade (#126) | (a) now, configurable later; show the number next to the word |
| Q3 | Where do saved scenarios live first? | (a) `localStorage` only (no ADR 012, no accounts); (b) `mosa.db` single-user; (c) wait for the shared/hosted decision | (a) as the stepping stone, same JSON as `.mosa.json` (#23) so it migrates to (b) |
| Q4 | Who is the UI for: owner-analyst only, or newcomers too? Drives glossary depth, onboarding, density | (a) expert-first, help on demand; (b) beginner-friendly default with "Advanced" | (b) for Summary, (a) for DCF and Risk |
| Q5 | Colour semantics: adopt blue (cheap) / orange (expensive) for valuation (plan 05), or keep green/red? | (a) blue/orange per plan; (b) keep green/red with icons and text; (c) both, user toggle | (a); red is only for errors |
| Q6 | Is the DCF tab still the landing tab for returning users? | (a) always Summary; (b) remember last tab per user; (c) Summary first, then last-used | (c) |
| Q7 | Should critical data-quality notes block or just warn? | (a) warn only; (b) mark verdict "low confidence" and grey the hero; (c) block when critical | (b) |
| Q8 | Mobile: first-class or best-effort? The sticky bar plus bottom sheet is M effort and changes DOM order | (a) first-class (#58); (b) responsive only, no sheet; (c) skip, desktop only | (a), after the Summary tab |
| Q9 | Add a theme toggle (light/dark/system) now? | (a) yes, with tokens; (b) system only | (a); it is cheap with tokens and helps screenshots |
| Q10 | Bundle budget: adopt the 250 kB gzip on `/` as a CI gate? Today 315.8 kB | (a) yes, fail CI; (b) warn only; (c) no budget | (b) until #76 lands, then (a) |
| Q11 | Is the LLM "explain this valuation" (#113, #130 successor) wanted, or templated plain language only (plan 05 8.3)? | (a) templated only; (b) templated, optional LLM later behind a budget guard | (a) |
| Q12 | Compare view: tickers via the API for any ticker, or only ones already opened (recents)? | (a) any ticker; (b) recents/saved only | (a), 2-4 tickers max |

## 8. Notes and caveats

- Contrast ratios were computed from the hex values in `index.css` (WCAG relative luminance), not measured in a browser; plan 05 section 3 lists the rest of the failures.
- I did not run the app against the live API or take screenshots; findings come from code reading, plus the screenshots in `docs/plans/assets/current-ui` which match the code at this commit. The fixture mode (`VITE_USE_FIXTURES=1`) is sufficient to check the DCF, MC, Relative and RI tabs.
- Plan statements were re-verified against code where possible. Where the plans cite line numbers (for example `Pages.tsx:19-39`), the code has moved slightly; the issues, not the line numbers, are the stable references.
- The `web/node_modules` symlink used for the check run is untracked and was not committed.
