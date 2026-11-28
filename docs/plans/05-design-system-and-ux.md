# 05: Design system and UX plan

> **Tracking issue:** [#203](https://github.com/yalicohen12/Mosa/issues/203) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

> **Status vs shipped (2026-11-21).** Much of this plan shipped (verdict sentence and chip, blue/orange valuation semantics, glossary and `<Term>`, table views, URL state, ⌘K). Where what shipped differs from this plan, **[plan 11](11-ui-ux-refresh.md) governs**:
> - **Navigation (§5.2):** the top bar with routes `summary/dcf/risk/peers` was not built. FCFF companies got a Workspace rail with sub-tabs, and banks kept the old tab row. Plan 11 §3.1 and ADR 031 replace both with one company shell and one tab row.
> - **Theme and tokens (§4):** a forced-dark company panel shipped against this plan and `DESIGN.md`. ADR 032 removes it, and the hex tokens give way to the generated OKLCH roles in [`assets/design-system-v2/`](assets/design-system-v2/) (plan 11 §4).
> - **Verdict thresholds (§6.2):** the shipped thresholds are ±20% on margin of safety (#215, editable in Settings), not ±15% on upside. The rule "show MoS only when positive, phrase the negative as a premium" stands and is not yet in the code (#365).
> - **Mobile (§6.8) and the verdict gauge:** they shipped and then regressed for FCFF companies in the Workspace redesign (#58 and #68 reopened).
> - **Compare (#142):** lowered behind ticker hovercards (#381).

Status: proposal (2026-11-20). Author: design review of `web/` running against fixtures (`VITE_USE_FIXTURES=1`), desktop 1440 px and mobile 390 px, light and dark.
Scope: the React app in `web/src` (Pages, Results, AssumptionPanel, SliderField, PriceValueChart, SensitivityHeatmap, MonteCarlo, Relative, `index.css`, `theme.ts`, `format.ts`). Work is tracked as GitHub issues (tracking issue [#203](https://github.com/yalicohen12/Mosa/issues/203)), not in this document.

## TL;DR

1. **The product never gives a verdict.** The header shows `Upside -45.6%` and `Margin of safety -83.7%` side by side: two negative numbers with different denominators and no explanation. Add a **verdict hero** (Undervalued / Fair / Overvalued, with a value-range bar and a one-sentence reason) and make Overview the default tab. Today it opens on DCF.
2. **Colour has no consistent meaning.** Green/red stands for "upside", "input high/low" (tornado), "number went up" (reverse DCF, where green actually means the market expects *more* than you do, which is bearish) and "Blended". Introduce semantic tokens: **valuation = blue (cheap) ↔ orange (expensive)**, safe for colour-blind users; **direction = neutral ink + ▲▼**; **error = red** only.
3. **Mobile is desktop stacked vertically.** On 390 px you scroll about 1,400 px of sliders (DCF) or about 1,000 px of distribution inputs (MC) before you reach any result, and the tab bar clips "Financials". Proposal: a sticky result bar, assumptions in a bottom sheet, and charts simplified for small screens.
4. **WCAG 2.2 AA fails in about 12 places.** Input borders are 1.4:1, `--pos` text is 4.0:1, heatmap labels are 2.4:1 in dark mode, the tooltips are clipped and hover-only CSS, tabs have no tabpanels or arrow keys, targets are 16–20 px, every page has the same `<title>`, and no chart has a text alternative.
5. **Plan:** Phase 1 (tokens, semantics, a11y fixes, URL tabs) is mostly S issues. Phase 2 is the verdict hero, the glossary/`<Term>` explainers and the mobile layout. Phase 3 is the MC "story", the Relative cleanup and the ECharts theme. Phase 4 is Watchlist and Compare, which depend on persistence from the other plans.

---

## Contents

1. [Method and evidence](#1-method-and-evidence)
2. [Heuristic audit per screen](#2-heuristic-audit-per-screen)
3. [Accessibility audit (WCAG 2.2 AA)](#3-accessibility-audit-wcag-22-aa)
4. [Design system](#4-design-system)
5. [Information architecture](#5-information-architecture)
6. [Screen redesigns (wireframes)](#6-screen-redesigns)
7. [Chart guidance for ECharts](#7-chart-guidance-for-echarts)
8. [Explainability and education patterns](#8-explainability-and-education-patterns)
9. [States: empty, loading, error, stale](#9-states-empty-loading-error-stale)
10. [Phasing, priorities and effort](#10-phasing-priorities-and-effort)

---

## 1. Method and evidence

- Ran `VITE_USE_FIXTURES=1 npm --prefix web run dev -- --port 5191`. Captured 47 screenshots: Search (empty and typed), Company loading, DCF, Overview, Monte Carlo, Relative, the `REIT` (unsupported) and `NOPE` (404) fixtures, and a focused tooltip. Each at 1440×900 and 390×844, light and dark. The Playwright MCP server could not start (no `/opt/google/chrome`), so the screenshots came from a `playwright-core` script against `/usr/bin/chromium`.
- Measured: no horizontal page overflow at either width. Page heights at 390 px: DCF 4,480 px, MC 3,212 px, Relative 3,830 px. Target sizes: `.reset` 20×22, `.tip` 16×16, header chips 26 px tall. Recorded the keyboard tab order (below). Computed contrast ratios for every token pair in `index.css`.
- Read every file in `web/src` plus `docs/architecture/frontend.md` and the unmerged `docs/roadmap/ideas.md` (origin/docs/ideas).
- Ran the `ui-ux-pro-max` design-system search for "fintech analytics stock valuation data-dense". It recommends a data-dense dashboard style, blue data colours with an amber accent, Fira Sans/Fira Code, and bullet/box/histogram charts with table fallbacks. The recommendations below adapt it: Mosa keeps its teal brand and adopts the blue/orange diverging scale for valuation, which is colour-blind-safe where red/green is not.

**Fixture caveat.** `fixtures/mc-result.json` and `fixtures/relative.json` use price **$349.21**, while `company.json` and `sensitivity.json` use **$270.40**. The fixture demo therefore contradicts itself: the header says $270 and the MC tab says "market price $349, 100th percentile". This is not a production bug, but fixtures are the only way to review the UI without the (currently missing) data, so it needs fixing (issue: *Make fixtures self-consistent*).

---

## 2. Heuristic audit per screen

Severity: **H** = blocks understanding or a decision, **M** = slows the user or invites misreading, **L** = polish.

### 2.1 Search (`/`, `pages/Pages.tsx:19-39`)

| # | Finding | Sev |
|---|---|---|
| S1 | A first visit with no recents shows only a title, one line of grey text and an input, then 700 px of blank space. Nothing explains what Mosa does or what you get, and there are no example tickers. The tagline ("Know what a stock is worth, and how wrong you can be…") appears nowhere in the UI. | M |
| S2 | The results list is a plain `<ul>` of links. There is no `combobox`/`listbox` semantics, no arrow-key navigation and no highlighted "Enter will open this" row. Enter silently opens `data[0]` (`Pages.tsx:28`). | M |
| S3 | Results show only ticker and name. There is no sector and no "supported / unsupported (bank, REIT)" hint, so users find out only after the 3–10 s company load. | M |
| S4 | `<h1>Mosa <small>margin of safety</small></h1>`: the brand is a bare word with no logo or mark. `favicon.svg` and `icons.svg` exist but are unused in the UI. | L |
| S5 | Recents live only in localStorage, so there is no watchlist. That is expected until persistence lands (see section 6.6). | L |

### 2.2 Company header (`components/Results.tsx:10-37`)

| # | Finding | Sev |
|---|---|---|
| C1 | **No verdict.** The headline numbers are "DCF value $147.21 · Upside -45.6% · Margin of safety -83.7%". MoS = 1 − price/value and upside = value/price − 1, so for an overvalued stock MoS becomes a large negative number that means nothing to a non-specialist. Nowhere does the screen say "overvalued", and nowhere does it say what −83.7% means. | H |
| C2 | Upside and MoS are both coloured with `upsideClass` (±15% thresholds in `format.ts:18-21`) in green/red. The ±15% "fair" band is invisible: it is neither stated nor drawn. | M |
| C3 | The Bear/Base/Bull chips are **buttons that change your assumptions** (`applyScenario`), but they look like read-only value pills. They duplicate the scenario picker in the Assumptions panel (`AssumptionPanel.tsx:86-91`), so the same action appears in two places with two visual styles. | M |
| C4 | **"Blended" means two different things.** The header chip "Blended $150" is the 25/50/25 probability blend of the scenarios (`Results.tsx:27`). The Relative tab's "Blended value $196.48" is w·DCF + (1−w)·relative (`Relative.tsx:50`). Same word, different numbers, two screens apart. | H |
| C5 | Price ($270.40) is in small 1.15 rem text, the same weight as the scenario chips. Price is the reference for everything on the page and should sit next to value at equal visual weight. | M |
| C6 | "as of 2026-11-19" covers both the price date and the filing date. The two are different and users will ask about each (the latest 10-Q vs the last close). | L |
| C7 | The "TV 54%" badge only shows above 75%. Fine as a warning, but nothing explains what TV means. | L |

### 2.3 Data-quality banner (`Pages.tsx:81-86`)

| # | Finding | Sev |
|---|---|---|
| D1 | "Data quality: 2 notes (warn)" is a full-width amber bar on every tab, more prominent than the valuation. Expanded, it shows raw field keys (`ttm_da_from_fy [warn] …`). The severity word is jargon and the field names are internal. | M |
| D2 | It does not say *which numbers* the warning affects. Relative's EV/EBITDA badge does (`daFlags`), but the header does not. | M |

### 2.4 Tabs (`Pages.tsx:87-92`)

| # | Finding | Sev |
|---|---|---|
| T1 | Tab state is `useState<Tab>('dcf')` (`Pages.tsx:62`): it is not in the URL, so refresh, back and shared links all lose it. The default is **DCF**, while Overview is the first tab, which tells new users the app starts in the expert workspace. | H |
| T2 | The tabs are styled as pill buttons (`aria-pressed`-style filled background) rather than as tabs, so they look like the scenario toggles directly beneath them. Three rows of near-identical pills (scenario chips, tabs, scenario picker) make it hard to tell which control is which. | M |
| T3 | A disabled "Financials" tab with only a `title` tooltip is a dead end with no explanation on touch devices. | L |
| T4 | At 390 px "Monte Carlo" wraps to two lines and "Financials" is clipped ("Financi") with no scroll affordance. | M |
| T5 | The tab names describe methods ("Monte Carlo", "Relative"), not the questions they answer ("How sure?", "vs peers"). | M |

### 2.5 Overview tab

| # | Finding | Sev |
|---|---|---|
| O1 | It contains a single chart (price vs value) and about 240 px of white space at 1440. The page that should answer "is it cheap?" holds the least content. | H |
| O2 | In PriceValueChart, the labels "Your DCF $147.2" (left) and "Base $147.2" (right) draw the same line twice when you are on Base. The bear–bull band is 6% opacity accent, which barely shows in light mode. The price line is the most salient element but is unlabelled: there is no "Price $270" end label. | M |
| O3 | There is no time-range control and no dataZoom. "5y weekly" is fixed. | L |

### 2.6 DCF tab (`AssumptionPanel`, `Results`, `SensitivityHeatmap`)

| # | Finding | Sev |
|---|---|---|
| F1 | **25 controls carry equal visual weight.** Horizon, growth, 10 margin and reinvestment fields, and 6 WACC fields each get a label, number box, slider and reset. The five drivers that explain more than 90% of value (growth Y1, target margin, WACC, terminal growth/multiple, horizon) are not distinguished from second-order ones (D&A start/end, NWC, SBC). | H |
| F2 | The provenance tooltip (`.tip`, `index.css:81-82`) is clipped by the panel's `overflow-y: auto` (`index.css:59`). The screenshot shows "3y revenue CAGR 4.1%, analyst-style f…" cut off. The tooltip is CSS `::after`, so it cannot be dismissed with Esc, cannot be selected, and screen readers only get it through `aria-label` on a focusable `role="note"` span. | H |
| F3 | The per-field reset `↺` is 20×22 px at 45% opacity when disabled (≈1.6:1). It is nearly invisible and there is no explanation of what "default" means: the origin scenario, per `store.ts:origin`. | M |
| F4 | The "Custom" scenario button is a `disabled` button with `aria-pressed` (`AssumptionPanel.tsx:90`). It is a status indicator dressed as a broken control. | M |
| F5 | "Reset" sits alone on a second row, right-aligned, far from the scenario row it resets. | L |
| F6 | The results column order is Price chart → Bridge → 13-column forecast table → Reverse DCF → Heatmap. The two most decision-relevant outputs (reverse DCF = "what you have to believe" and sensitivity = "how fragile") sit below an 800 px table. | M |
| F7 | The bridge is a text table. The proposed waterfall (ideas.md D) would make "EV → equity → per share" readable at a glance. TV share is a teal progress bar that only turns amber above 75%. | L |
| F8 | **Reverse DCF colour is semantically inverted** (`Results.tsx:136`). "Market-implied 22.49% vs yours 7.00% ▲ 15.49 pt" is green, but it means the price needs far more growth than you believe, which is a *bearish* signal for a buyer. "WACC 6.35% vs 9.62% ▼" is red. Direction should be neutral ink, and the meaning ("market is more optimistic than you") should be in words. | H |
| F9 | Heatmap: `visualMap.show: false` (`SensitivityHeatmap.tsx:36`) means there is **no colour legend**. The ±50% clamp saturates quickly. The base cell is marked with a 2 px border that is hard to find. The y-axis name "g" floats above the plot. In dark mode the luminance order flips: cells near the price are darkest, because the scale goes neg → `surface` → pos and `surface` is near-black. | M |
| F10 | Heatmap labels are always `t.text` (`SensitivityHeatmap.tsx:39`): 3.3:1 on light `--neg`, 2.4:1 on dark `--neg`. | H (a11y) |
| F11 | The heatmap is always WACC × g, even with the exit-multiple method (known issue in BRIEF). The UX consequence is that the click-to-apply silently does nothing (`Pages.tsx:72`, the `pick` early return). | M |
| F12 | The validation banner prints internal keys ("terminal_growth: …", `Pages.tsx:104`). | M |

### 2.7 Monte Carlo tab (`components/MonteCarlo.tsx`)

| # | Finding | Sev |
|---|---|---|
| M1 | The headline "P(value > price) **0%**" uses notation and puts the number first with no sentence. "Expected return -51.9%" reads as a forecast of stock return when it is mean(value)/price − 1. | H |
| M2 | When the price lies beyond P99, every histogram bar is red (`MonteCarlo.tsx:149`, which colours a bar red when it lies below the price) and the price marker is dropped (`:136`, `inside(r.price)`). The only clue is subtitle text. The chart becomes a red wall with no reference point. | H |
| M3 | Histogram x-axis labels are rounded bin mid-points on a category axis ($91, $102, $112…). Uneven, and they cannot carry a value marker without the hidden second axis hack (`xAxisIndex: 1`). | L |
| M4 | Tornado bars are red for "value below DCF" and green for "above". That is the same red/green pair as the valuation semantics, and not colour-blind-safe. The labels embed the variance share ("WACC · 18%") but rows are not sorted by it: 49%, 18%, 31%, 0%, 2% (sorted by swing, which is fine but confusing next to the variance %). At 390 px the `grid.left: 200` leaves about 150 px of plot, and the axis labels collide ("$14$15$16…"). | M |
| M5 | The distribution editor (5 variables × 5 inputs + correlations) sits *above* the results on mobile: about 1,000 px before the first number. On desktop it is a dense grid of unlabelled-looking boxes ("Dist / Centre / Std dev / Min / Max") with no preview of each distribution's shape. | M |
| M6 | The percentile table mixes stats (P5…P95, mean) with reference rows (Your DCF, Market price), sorted together. Good idea, but "Market price … 0%" as the last row is odd and its emphasis is styled the same as "Your DCF". | L |
| M7 | "How wrong can I be?" is the product's tagline question, but it sits fourth on the page, as a bulleted list. | M |
| M8 | Seed and Draws are expert controls shown first. | L |

### 2.8 Relative tab (`components/Relative.tsx`)

| # | Finding | Sev |
|---|---|---|
| R1 | The football field has 17 rows (DCF, 7 peer multiples, 7 own-history, 52-week range, blend) in four colours, three of which are not semantic (slate, amber, grey). The amber "own history" colour reuses `--warn`, so it reads as a warning. | M |
| R2 | "Blended" is drawn in `--pos` green (`Relative.tsx:77`), implying "good". | M |
| R3 | The multiples table has 8 columns of numbers with no visual encoding of where AAPL sits between the peer and own-history ranges. Users must compare 38.9x against "18.2x – 59.9x" in their heads. "In blend" yes/no is its own column. | M |
| R4 | The five small-multiple history charts are good (band, median, now-dot). At 1440 the fifth wraps onto its own row (4 + 1). At 390 they stack to 5×190 px. | L |
| R5 | Peers editing sits below a 9-row table. The chip × buttons are about 20 px. The add input spans the whole width with three buttons, and "Apply" is the primary action but sits after "Add". | L |
| R6 | The long caveat paragraph (ADR 011, lease treatment) is valuable, but it is set as 13 px grey text at the bottom where nobody reads it. Move it into contextual `<Term>` explanations (section 8). | L |

### 2.9 Unsupported, error and loading states

| # | Finding | Sev |
|---|---|---|
| E1 | Unsupported (REIT) shows a centred title and one amber pill: "Not supported yet: REIT (use FFO-based models)". No next step, no price chart, no link to Relative (multiples would still work), no "why". A dead end. | M |
| E2 | Loading shows one spinner line, "Loading AAPL… first load can take a few seconds". No skeleton, so the layout jumps when the header arrives (CLS). The Relative first load is about 10 s with only a text spinner. | M |
| E3 | Fixture mode returns AAPL data for any ticker except `REIT` and `NOPE` (`api/client.ts:47-52`), so the 404 and error states can only be reviewed by URL magic words. Document them, or add a `?fixture=` switch. | L |
| E4 | `document.title` is "Mosa" on every route (no code sets it). | M |

### 2.10 Keyboard walk-through (desktop, DCF default)

Tab order recorded: `← Search` → Bear $100 → Base $147 → Bull $207 → Data quality summary → Overview/DCF/Monte Carlo/Relative (each a Tab stop) → Bear → Base → Bull → Reset → Growth summary → about 30 more inputs → results. A keyboard user goes through **40+ stops** before reaching a single result. There is no skip link and no landmark for results (`<div className="results">`).

---

## 3. Accessibility audit (WCAG 2.2 AA)

Contrast ratios computed from `index.css` tokens.

| SC | Issue | Evidence | Fix |
|---|---|---|---|
| 1.4.3 Contrast (text) | `--pos #2f8f5b` on white = **4.04:1**. Used for upside, MC expected return and reverse-DCF Δ, all at 15–17 px. | `index.css:3,26` | New tokens (section 4), with every text pair ≥ 4.5:1. |
| 1.4.3 | Heatmap labels: `#1d2023` on `#c2443a` = **3.26:1** (light). `#e6e8ea` on `#ef6f63` = **2.40:1** (dark). | `SensitivityHeatmap.tsx:39` | Pick the label colour per cell from luminance (`onColor(bg)` helper). |
| 1.4.3 | Warn badge: `#b7791f` on `#fbf0d9` = **3.22:1** at 11 px. | `index.css:45` | `--warn-fg #8A5A00` on `--warn-bg` = 5.2:1. |
| 1.4.11 Non-text contrast | Input and button borders `#dedbd2` on white = **1.38:1**. Dark `#2f353b` on `#1c2024` = **1.32:1**. Number fields have no other boundary. | `index.css:21,77` | `--border-strong` (≥ 3:1) for interactive boundaries; keep `--border` for dividers only. |
| 1.4.11 | Disabled reset `↺` at opacity .45 ≈ 1.6:1. It is disabled, so exempt, but the *enabled* state uses the same glyph at 13 px accent. | `index.css:79` | Icon button component with a 24 px target and a visible label on hover/focus. |
| 1.4.1 Use of colour | The histogram's below/above price, the tornado's down/up, the heatmap's upside, the football-field series and the verdict colour are all conveyed by colour alone. The heatmap has no legend at all. | `MonteCarlo.tsx:149,184-185`; `SensitivityHeatmap.tsx:36` | ECharts `aria.decal` patterns, direct labels, legends, text verdicts with icons. |
| 1.4.13 Content on hover or focus | `.tip` tooltip is CSS `::after`: not dismissible (Esc), not hoverable, and **clipped** inside `.panel { overflow-y: auto }`. | `index.css:59,81-82`; screenshot `d-light-08-tip-page.png` | `<Term>`/`<Info>` popover via the Popover API or a portal, with Esc to close and click/tap to open. |
| 2.5.8 Target size (minimum) | `.tip` 16×16, `.reset` 20×22, peer-chip ×, MC correlation ×. All are below 24×24 and adjacent to other targets. | measured | 24 px minimum hit area (44 px on touch via `@media (pointer: coarse)`). |
| 4.1.2 Name, role, value | `role="tab"` without `aria-controls`, no `role="tabpanel"`, no roving tabindex or arrow keys. A disabled tab is announced with no reason. The Custom scenario is a disabled button with `aria-pressed`. | `Pages.tsx:87-92`; `AssumptionPanel.tsx:90` | `<Tabs>` component (APG pattern), Custom as a status text. |
| 2.4.1 Bypass blocks | No skip link. 40+ tab stops before results. | keyboard walk-through | "Skip to results" link; `<main>`, `<aside>`, `<section aria-labelledby>` landmarks. |
| 2.4.2 Page titled | Every route is titled "Mosa". | `index.html` | `useDocumentTitle('AAPL · $147 value · Overvalued — Mosa')`. |
| 2.4.3 / 2.4.11 Focus order, focus not obscured | Route change leaves focus on the clicked link (now removed from the DOM), so focus is lost. Sticky panel is OK. | `main.tsx` | Focus `<h1>` on route change; ensure a sticky result bar doesn't cover the focused field (2.4.11). |
| 1.3.1 Info and relationships | The search hit list is not a listbox. Multiples/peers tables use `<th>` with no `scope` (`Relative.tsx:135,229`). Range inputs are labelled "X slider" separately from the number field, which duplicates announcements. Sliders have no `aria-valuetext`, so "0.07" is read instead of "7 percent". | code | Combobox pattern; `scope`; one label + `aria-valuetext`. |
| 4.1.3 Status messages | Results going stale or fresh, MC run completion and peer recompute are not announced (only `aria-busy`). | `Pages.tsx:103`, `MonteCarlo.tsx:252` | Polite live region: "Value updated: $152.10, overvalued by 44%". |
| 1.4.4 / 1.4.12 Resize text | Root `font-size: 15px` overrides the user's preferred size. Chart text is a fixed 10–11 px. | `index.css:5` | `font-size: 100%`, rem tokens, minimum chart text 12 px. |
| 2.3.3 / motion | The spinner ignores `prefers-reduced-motion`. ECharts animation is already off, which is good. | `index.css:37-38` | Reduced-motion media query; keep chart animation off. |
| 1.1.1 / charts | Every chart is a `role="img"` with a generic label ("Sensitivity heatmap of value per share") and no data-table alternative. | all chart components | Generated summary sentence + "View as table" toggle per chart (section 7). |

---

## 4. Design system

Goal: **one token layer in CSS** (`web/src/styles/tokens.css`) read by both CSS and ECharts (`theme.ts` already reads CSS variables; extend `VARS`). No component library. A small set of house components in `web/src/ui/`.

### 4.1 Colour tokens

Principles: (1) teal stays the **brand/interactive** colour. (2) **Valuation semantics use a blue ↔ orange diverging scale**, which is colour-blind-safe and frees red/green from double duty. (3) **Direction is neutral**: ▲▼ in ink. (4) **Red is reserved for errors and destructive actions.** (5) Price is always **ink** (the market). Your value is always **brand teal**.

All pairs below were computed. Text tokens are ≥ 4.5:1 on `surface` and `bg`; `border-strong` is ≥ 3:1.

| Token | Light | Dark | Use | Contrast (on surface, L / D) |
|---|---|---|---|---|
| `--bg` | `#F7F7F4` | `#111417` | page | — |
| `--surface` | `#FFFFFF` | `#181C20` | cards | — |
| `--surface-2` | `#F1F1EC` | `#20252A` | table zebra, historical columns, inputs | — |
| `--border` | `#E2E0D8` | `#2C3238` | dividers only (decorative) | — |
| `--border-strong` | `#80868D` | `#6B737B` | input, button and slider-track boundaries | ≥ 3.2 / 3.6 |
| `--text` | `#16191C` | `#E8EAEC` | primary | 17.7 / 14.2 |
| `--text-2` | `#4A5057` | `#B4BBC2` | secondary labels | 8.2 / 8.8 |
| `--text-3` | `#61676E` | `#959DA5` | captions, axis labels | 5.7 / 6.2 |
| `--brand` | `#0F6B5C` | `#4FC3AD` | links, primary button, focus ring, **your value** | 6.4 / 8.0 |
| `--on-brand` | `#FFFFFF` | `#111417` | text on brand | 6.4 / 8.6 |
| `--price` | `= --text` | `= --text` | market price line and marker | — |
| `--val-under` | `#1C5FB8` | `#6EA8FF` | undervalued (value > price) | 6.2 / 7.1 |
| `--val-under-bg` | `#E6EEF9` | `#15263D` | verdict pill bg | under on bg 5.3 / 6.3 |
| `--val-fair` | `#5B6168` | `#A3AAB1` | within ±15% | 6.3 / 7.3 |
| `--val-over` | `#B4470C` | `#FF9B5E` | overvalued (price > value) | 5.5 / 8.2 |
| `--val-over-bg` | `#FBEADF` | `#3A2216` | verdict pill bg | over on bg 4.7 / 7.1 |
| `--warn` | `#8A5A00` | `#F0B44C` | data-quality and model warnings | 5.9 / 9.3 |
| `--warn-bg` | `#FBF0D9` | `#33280F` | | 5.2 / 7.8 |
| `--danger` | `#B42318` | `#FF7A6E` | errors, destructive | 6.6 / 6.7 |
| `--danger-bg` | `#FDECEA` | `#3A1C1A` | | |
| `--focus` | `#0F6B5C` | `#4FC3AD` | 2 px ring + 2 px offset | |

**Diverging valuation ramp** (heatmap, histogram, watchlist heat), 7 steps centred on *price* (upside 0). Light: `#1C5FB8 #4F86CF #A9C3E8 #F1F1EC #F2BE9C #DE8150 #B4470C`. Dark: `#6EA8FF #4C7FC4 #2C4466 #20252A #6B3F25 #B4652F #FF9B5E`. In dark mode the ramp gets *brighter* towards the extremes, so "far from price" always means "more salient" in both themes (fixes F9). Cell label colour = whichever of `--text` / `--on-brand`-like `#FFFFFF`/`#111417` has the higher contrast with the cell (helper `onColor()` in `theme.ts`).

**Categorical series** (football field, compare). Distinguished by hue *and* by decal or marker shape:
`--series-dcf` = brand teal, `--series-peers` = `#6B5CA5` (light) / `#A99BE0` (dark) violet, `--series-history` = `#7A6A4F` / `#C2B08A` taupe (not amber, which belongs to warn), `--series-range` = `--text-3`, `--series-blend` = `--text` (ink, bold).

**Scenarios.** Bear/Base/Bull are *not* colour-coded red/grey/green. They are neutral pills with dashed/solid/dashed line styles in charts. A scenario is an assumption set, not a judgement.

**Theme switching.** Add `[data-theme="light|dark"]` overrides on `:root` next to the existing media query, plus a toggle in the top bar (System / Light / Dark, stored in localStorage). `useChartTheme` (`theme.ts:18-27`) must also observe a `MutationObserver` on `data-theme`, not only `matchMedia`.

### 4.2 Typography

- Family: **Inter** (variable, self-hosted via `@fontsource-variable/inter`: no Google Fonts call in a self-hosted, privacy-respecting app), fallback `system-ui`. Numerals: `font-feature-settings: "tnum" 1, "cv11" 1` on every numeric element (`.num`, tables, KPIs). Inter's tabular figures and the single-storey `a` keep dense tables calm. Optional mono `JetBrains Mono` only for formulas in explainers. The skill's Fira pairing reads "developer tool". Mosa is closer to a research product, so it gets one well-hinted sans.
- Root `font-size: 100%` (16 px). Scale (rem/px, line-height):

| Token | Size | LH | Weight | Use |
|---|---|---|---|---|
| `--fs-display` | 2.5rem / 40 | 1.1 | 650 | verdict value in hero |
| `--fs-h1` | 1.75rem / 28 | 1.2 | 650 | ticker + name |
| `--fs-h2` | 1.25rem / 20 | 1.3 | 600 | card titles |
| `--fs-h3` | 1rem / 16 | 1.4 | 600 | sub-sections |
| `--fs-body` | 0.9375rem / 15 | 1.5 | 400 | body, tables on desktop |
| `--fs-small` | 0.8125rem / 13 | 1.45 | 400 | captions, axis names |
| `--fs-micro` | 0.75rem / 12 | 1.35 | 500 | badges, chart labels (**minimum**) |

- Card titles stop using uppercase H2 "ASSUMPTIONS" (letter-spaced uppercase is hard to scan in a dense UI). Use sentence case at `--fs-h2`, with the unit/caption as a `--text-3` suffix as today.
- KPI numbers: `--fs-h1` or `--fs-display`, weight 650, tabular figures, and a unit in `--fs-small` `--text-2` (e.g. `$147` `.21` with the cents smaller in the hero only).

### 4.3 Spacing, radii, elevation, layout

- Spacing (4 pt): `--sp-1 4, --sp-2 8, --sp-3 12, --sp-4 16, --sp-5 24, --sp-6 32, --sp-7 48`. Card padding `--sp-4` on mobile, `--sp-5` on desktop. Gap between cards `--sp-4`. Section gap `--sp-6`.
- Radii: `--r-sm 4` (inputs, badges), `--r-md 8` (buttons, chips), `--r-lg 12` (cards), `--r-pill 999`.
- Elevation: level 0 is flat with `--border` (cards; keep the current flat look). Level 1 is `0 1px 2px rgb(0 0 0 / .06), 0 1px 1px rgb(0 0 0 / .04)` (sticky result bar). Level 2 is `0 8px 24px rgb(0 0 0 / .12)` (popovers, menus). Level 3 is `0 16px 48px rgb(0 0 0 / .24)` plus a 50% scrim (bottom sheet, dialog). In dark mode, use a lighter surface (`--surface-2`) instead of a shadow for levels 1–2.
- Z-index: `base 0, sticky 10, popover 40, sheet 50, toast 60`.
- Breakpoints: `sm 480, md 768, lg 1100 (existing), xl 1440`. Content max-width 1440 (currently 1500).
- Motion: `--dur-fast 120ms, --dur 200ms, --ease-out cubic-bezier(.2,.8,.2,1)`. Animate only opacity, transform, and the stale dim. Disable under `prefers-reduced-motion`.

### 4.4 Component inventory (`web/src/ui/`)

| Component | Replaces / new | Notes |
|---|---|---|
| `TopBar` | new | logo, inline search (⌘K), Watchlist, Compare, theme toggle |
| `Tabs` / `TabPanel` | `Pages.tsx:87-92` | APG tabs, roving tabindex, URL-driven, underline style (not pills) |
| `SegmentedControl` | `Toggle` (`AssumptionPanel.tsx:42`) + scenario picker | radiogroup, arrow keys, 32 px height (40 px on coarse pointers) |
| `VerdictPill` | `upsideClass` | icon + label + colour: ◆ Undervalued / ● Fair / ▲ Overvalued |
| `KPI` | `.tile` divs | label (`<Term>`), value, delta, caption; `aria-describedby` |
| `RangeBar` (bullet) | new | bear–bull bar, price tick, value tick; SVG, no ECharts (it is tiny and must be crisp) |
| `NumberField` + `SliderField` | `SliderField.tsx` | one label, `aria-valuetext`, unit adornment inside the input, reset as an `IconButton` |
| `IconButton` | `.reset`, `×` | 24 px minimum target, `aria-label`, tooltip |
| `Term` / `InfoPopover` | `.tip` | popover with Esc to close, a portal so it is never clipped, content from the glossary (section 8) |
| `Card` (+ `CardHeader` with title, caption, actions) | `.card` + `h3` | `aria-labelledby` |
| `DataTable` | `.forecast`, `.reverse`, `.bridge`, `.mult` | sticky first column, `scope`, optional sort with `aria-sort`, density prop |
| `ChartFrame` | the wrapper in every chart | title, summary sentence, legend, "Table" toggle, loading skeleton, error + retry |
| `Banner` | `.banner` | info, warn, danger, with an optional action button |
| `Skeleton` | new | block/line shapes matching the hero, cards and charts |
| `BottomSheet` | new | mobile assumptions and MC distributions; focus trap; Esc and swipe-down to close |
| `StickyResultBar` | new | value, verdict, Δ vs base, "Edit" (mobile); stale indicator |
| `Toast` / live region | new | "Value updated", "Peers recomputed" (polite) |
| `EmptyState` | new | icon, sentence, primary action |

---

## 5. Information architecture

### 5.1 Today

```
/            Search (+ recents)
/c/:ticker   Header · DQ banner · [Overview | DCF* | Monte Carlo | Relative | Financials(disabled)]   (*default, not in URL)
```

### 5.2 Proposed

```
TopBar: [Mosa]  [Search ⌘K ..........]  Watchlist  Compare  [◐]
/                         Home: search hero, recents, watchlist preview, "how Mosa works" (3 steps)
/c/:t                     -> redirects to /c/:t/summary
/c/:t/summary             Verdict hero · what you must believe · football field (compact) · price vs value
/c/:t/dcf                 DCF workspace (assumptions + results)
/c/:t/risk                "How sure?" (Monte Carlo story)
/c/:t/peers               Multiples vs peers and own history (current Relative)
/c/:t/financials          (phase 4+) statements + data quality detail
/watchlist                saved tickers table (needs persistence)
/compare?t=AAPL,MSFT,GOOGL 2–4 tickers side by side
/glossary                 all terms (also reachable from every <Term>)
```

Rules:
- **Tabs are routes** (`react-router` nested routes), so refresh, back and share all work. Tab labels pair a question with the method: **Summary**, **DCF**, **Risk** (subtitle "Monte Carlo"), **Peers** (subtitle "Multiples"), **Financials**.
- **Assumptions are global to the company page**, not to the DCF tab. Changing growth on DCF updates the Summary verdict and marks Risk as stale (already the case in the store). The sticky result bar is visible on every tab.
- **Shareable state**: encode non-default assumptions in the query string (`/c/AAPL/dcf?g1=0.09&wacc=0.085`). This idea is in ideas.md D. It is cheap because `Assumptions` is flat, and it is the precursor to saved valuations.
- Data quality moves from a full-width banner to a **header badge** ("2 data notes") that opens a popover listing affected numbers in plain language. Critical issues still render as a banner.
- The header "Blended $150" chip is **renamed "Probability-weighted $150"**, and the Relative card is **renamed "DCF + multiples blend"** (fixes C4).

---

## 6. Screen redesigns

The wireframes are at desktop width unless marked. `[ ]` = control, `▮` = bar, `│` = marker.

### 6.1 Home / search

```
┌ TopBar ───────────────────────────────────────────────────────────────────────┐
│ ◆ Mosa        [ 🔍 Search ticker or company           ⌘K ]   Watchlist  Compare  ◐ │
└───────────────────────────────────────────────────────────────────────────────┘

      Know what a stock is worth,
      and how wrong you can be before you lose money.

      [ 🔍  AAPL, Apple…                                         ]
      ┌───────────────────────────────────────────────────────────┐
      │ ▸ AAPL  Apple Inc.            Technology      ● supported  │  ← arrow keys, Enter
      │   AMZN  Amazon.com Inc.       Consumer        ● supported  │
      │   JPM   JPMorgan Chase        Financials      ○ banks: soon│
      └───────────────────────────────────────────────────────────┘

      Recent   [AAPL ▲ Overvalued]  [KO ● Fair]  [MSFT ▲ Overvalued]   ← verdict cached locally
      Try      AAPL · KO · COST · NVDA                                ← first visit only

      How it works
      ① Free SEC filings + prices  →  ② Your assumptions, three scenarios  →  ③ A value range and the odds
```

- Search becomes an APG **combobox**. Each hit shows sector and a support hint (the backend knows the SIC → bank/REIT/insurer rule; add `supported: bool, reason?` to `/tickers/search`; API dependency).
- Recents cache the last verdict and value, computed client-side when the page loaded. Watchlist preview appears once persistence exists.

### 6.2 Company Summary: the "verdict" hero

```
┌──────────────────────────────────────────────────────────────────────────────────────┐
│ AAPL  Apple Inc.                         Technology · Consumer Electronics   ☆ Watch  ⤴ Share │
│ Price $270.40  (close 2026-11-19)   Financials: 10-Q 2026-09-27   ⚠ 2 data notes          │
├──────────────────────────────────────────────────────────────────────────────────────┤
│  ▲ OVERVALUED                                                                          │
│  Our base value is $147, 46% below the price.                                     │
│                                                                                        │
│   Bear $100        Base $147                Bull $207                    Price $270    │
│   ├────────────────────┼─────────────────────┤ · · · · · · · · · · · · · · │           │
│   ▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮▮                               ▲           │
│   └ value range (your scenarios) ┘                    price is above even the bull case │
│                                                                                        │
│  ┌─ DCF (base) ─────┐ ┌─ DCF + multiples ─┐ ┌─ Odds (Monte Carlo) ─┐ ┌─ Margin of safety ⓘ ┐│
│  │ $147   −46%      │ │ $196   −27%       │ │ 0.2% chance value     │ │ none: price needs a  ││
│  │                  │ │ w = 50% DCF       │ │ exceeds price         │ │ 84% premium to value ││
│  └──────────────────┘ └───────────────────┘ └───────────────────────┘ └──────────────────────┘│
└──────────────────────────────────────────────────────────────────────────────────────┘
┌ What you have to believe to pay $270 ───────────────────────────────────────────────┐
│ Revenue growth next year   yours 7.0%  ●──────────────────────────● 22.5% market      │
│ Target EBIT margin         yours 34%   ●─────────────────────────────────● 65.7%      │
│ WACC                       market 6.4% ●──────● 9.6% yours                            │
│ Terminal growth            no rate within the allowed range justifies the price          │
│ "The price assumes Apple grows 3× faster than your base case."   → Open DCF           │
└────────────────────────────────────────────────────────────────────────────────────┘
┌ Value vs price, 5y ────────────────────────┐ ┌ Football field (compact) ──────────────┐
│ (price line + bear–bull band + value line) │ │ DCF        ▮▮▮▮│                        │
│                                            │ │ Peers      ▮▮▮▮▮▮▮▮▮│▮▮▮▮                │
│                                            │ │ Own hist.  ▮▮▮▮▮│                        │
│                                            │ │ 52-week        ▮▮▮▮▮│                    │
│                                            │ │ Blend      ▮▮▮▮▮▮│      price │          │
└────────────────────────────────────────────┘ └────────────────────────────────────────┘
```

**Verdict rule** (client-side, `web/src/verdict.ts`, unit-tested), using `upside = value/price − 1`:

| upside | Verdict | Token | Icon |
|---|---|---|---|
| ≥ +30% | Undervalued, wide margin | `--val-under` | ◆◆ |
| +15% … +30% | Undervalued | `--val-under` | ◆ |
| −15% … +15% | Roughly fair | `--val-fair` | ● |
| −30% … −15% | Overvalued | `--val-over` | ▲ |
| < −30% | Overvalued, well above the bull case if price > bull | `--val-over` | ▲▲ |

The ±15% band reuses `UP_THRESHOLD`/`DOWN_THRESHOLD` (`format.ts:18-19`) and becomes **explicit, drawn and explained**. "Margin of safety" is shown only when positive ("MoS 32%: the price can fall short of value by 32% before you lose"). When negative it is phrased as a **premium** ("the price is 84% above value"). This removes the −83.7% number.

**Confidence qualifier** (secondary line): "Low confidence: terminal value is 78% of EV, 2 data notes" when `tv_share > 0.75` or there is a critical data-quality note. This makes existing warnings part of the verdict instead of a separate banner.

The hero needs: company + base valuation (exists), the MC result (fetched lazily; show "Run the odds" if absent rather than auto-running 10k draws), and `/relative` (≈10 s first load, so show a skeleton for that one tile only).

### 6.3 DCF workspace

```
┌ Sticky result bar (all tabs) ───────────────────────────────────────────────────────┐
│ AAPL  Value $147.21  ▲ Overvalued −46%   vs Base: ±0   [Bear][Base●][Bull] Custom ✎ ↺ │
└──────────────────────────────────────────────────────────────────────────────────────┘
┌ Assumptions (aside, 360px) ───┐ ┌ Results ────────────────────────────────────────────┐
│ KEY DRIVERS                    │ │ ┌ Value build (waterfall) ────────────────────────┐ │
│ Revenue growth, Y1  ⓘ  [ 7.0 %]│ │ │ PV FCFF ▮▮▮▮ + PV TV ▮▮▮▮▮ = EV − debt − leases   │ │
│ ═══════●══════════  +1pt ≈ +$6 │ │ │ + cash = equity ÷ shares = $147.21               │ │
│ Target EBIT margin ⓘ  [34.0 %] │ │ │ TV is 54% of EV  ▮▮▮▮▮▮▮▯▯▯▯ (OK < 75%)           │ │
│ ════════════●═════ +1pt ≈ +$4  │ │ └──────────────────────────────────────────────────┘ │
│ WACC ⓘ        9.62% computed   │ │ ┌ What the price implies (dumbbell, as Summary) ──┐ │
│   [edit components ▾]          │ │ └──────────────────────────────────────────────────┘ │
│ Terminal  (•Gordon ○Exit mult) │ │ ┌ Sensitivity  [WACC × g ▾]  legend ◀under─fair─over▶│ │
│ Terminal growth ⓘ [ 2.50 %]    │ │ │  9×7 grid, diverging around price, base ◉ outline │ │
│ Horizon  [10 y]                │ │ └──────────────────────────────────────────────────┘ │
│ ─────────────────────────────  │ │ ┌ Forecast (USD m)  [Compact | Full]  ⤓ CSV ──────┐ │
│ ▸ Margins & reinvestment (8)   │ │ │ Revenue ▁▂▃▄▅▆▇ sparkline column + table         │ │
│ ▸ Cost of capital detail (6)   │ │ └──────────────────────────────────────────────────┘ │
│ ▸ Growth path per year         │ │  Price vs value chart moves to Summary            │
│ ▸ Options: mid-year, SBC       │ │                                                     │
└────────────────────────────────┘ └─────────────────────────────────────────────────────┘
```

- **Key drivers first** (five fields, open). The rest go in collapsed groups, each with a count and a "• 2 changed" dot. This fixes F1 without removing anything.
- **Impact hint** "+1pt ≈ +$6" next to each key driver. Compute from the sensitivity grid when that driver is a grid axis. Otherwise make one extra `/valuation` call per driver on idle (5 calls, debounced) or add `elasticities` to the valuation response (preferred; API dependency, S).
- **Order**: value build → what the price implies → sensitivity → forecast table (collapsible "Compact" shows Revenue, EBIT margin, FCFF and PV only). The decision content goes first and the audit trail last.
- **Sensitivity**: an axis picker (WACC × g, WACC × exit multiple when the method is exit, growth × margin). Fixes F11 together with the known backend issue. Show the legend. Mark the base cell with ◉ and a bold border. Label every cell; colour from the diverging ramp centred on price.
- **Validation errors** appear inline under the field (they already do via `errors[key]`). The top banner uses human labels from the glossary, not keys.
- **Reset semantics**: the per-field reset tooltip reads "Reset to Base: 7.0%" (origin scenario name). "Custom" becomes a status chip "Custom (3 changes)" with a menu: *Save as…* (persistence), *Show changes*, *Reset all*.

### 6.4 Risk tab: the Monte Carlo story

Order it as a story that answers the tagline: **odds → shape → drivers → what would have to be true → (edit)**.

```
┌ The odds ─────────────────────────────────────────────────────────────────────────┐
│ In 10,000 simulated futures built from your uncertainty ranges, Apple's value       │
│ exceeds today's $270 price in 0.2% of them (22 draws).          [Edit uncertainty ✎] │
│ Median $162 (−40%)  ·  Bad case (P10) $117 (−57%)  ·  Good case (P90) $226 (−16%)    │
└───────────────────────────────────────────────────────────────────────────────────┘
┌ Distribution of value per share ──────────────────────────────────────────────────┐
│        ▁▃▅▇█▇▆▅▄▃▂▁▁                                                     price ▶ $270 │  ← off-scale marker
│   ├P10──────P50──────P90┤      your DCF │                                            │
│   bars: under-ramp left of DCF, neutral; area right of price shaded under-blue      │
└───────────────────────────────────────────────────────────────────────────────────┘
┌ What moves the value most (tornado) ──────┐ ┌ How wrong can I be? ───────────────────┐
│ Revenue growth Y1   ◀▮▮▮▮│▮▮▮▮▮▮▶  49%    │ │ To justify $270 you would need:          │
│ Target margin         ◀▮▮│▮▮▮▶     31%    │ │  • Y1 growth 26.2% (you: 7.0%)  ×3.7     │
│ WACC                 ◀▮▮▮│▮▮▮▮▶    18%    │ │  • WACC 5.9% (you: 9.6%)                 │
│ low input ░ / high input ▓ (pattern)      │ │  • No margin up to 80% is enough         │
└───────────────────────────────────────────┘ └──────────────────────────────────────────┘
▸ Percentile table   ▸ Model notes (TV share 53%, 0% rejected, seed 42, 10,000 draws)
```

- **Edit uncertainty** opens the distributions editor as a right drawer (desktop) or bottom sheet (mobile). Each variable row shows a 120×28 px **inline density sparkline** of its distribution, with the clamp min/max as ticks, so "Std dev 4" becomes visible. Seed and Draws go under "Advanced".
- Histogram: a value axis (not category) with real `$` ticks. Bars are neutral (`--text-3` at 40%). The region **right of the price** is shaded `--val-under` at 15%, labelled "value > price: 0.2%". When the price is beyond P99, draw an **off-scale marker** at the right edge: "▶ price $270 (beyond all but 0.2% of outcomes)". Fixes M2 without making the chart a red wall.
- Tornado: sort by variance share, with the share in a right-aligned column, not glued into the label. Low-input and high-input bars use `--text-3` (light) and `--brand` (solid) plus a decal, not red/green. On mobile put the labels above the bars (full width) and use 3 x-ticks.
- "Expected return" is renamed **"Mean value vs price"**, with a `<Term>` explaining that it is not a return forecast.

### 6.5 Peers (Relative)

```
┌ DCF + multiples blend ─────────────┐ ┌ Football field ([Grouped ●] [All 17 rows]) ─────────┐
│ $196  ▲ Overvalued −27%            │ │ DCF bear–bull      ▮▮▮▮▮│                      │     │
│ range $145 – $408                  │ │ Peers (4 core)       ▮▮▮▮▮▮▮▮▮▮│▮▮▮▮▮▮▮▮▮        │     │
│ Weight  DCF ●━━━━━○━━━━ multiples  │ │ Own history (4)     ▮▮▮▮▮│                     │     │
│         50%            50%         │ │ 52-week range           ▮▮▮▮▮▮▮              │     │
│ ⓘ How the blend works              │ │ Blend               ▮▮▮▮▮▮▮▮│               price│     │
└────────────────────────────────────┘ └──────────────────────────────────────────────────┘
┌ Multiples ─────────────────────────────────────────────────────────────────────────────┐
│ Multiple   AAPL   vs peers (25–75th, median │, AAPL ◆)     vs own 10y              In blend│
│ P/E ⓘ      38.9x  ├────▮▮▮▮│▮▮▮▮▮──────┤ ◆ above 75th          ├▮▮│▮▮┤   ◆ 10y high   ✓   │
│ EV/EBITDA⚠ 30.1x  ├──▮▮▮│▮▮▮▮▮▮▮▮───┤ ◆ upper half              ├▮▮│▮┤    ◆ 10y high   ✓   │
│ P/B        45.9x  ├▮│▮▮┤                         ◆ far above  ├▮▮▮│▮▮▮┤  ◆ 76th pct      –   │
└──────────────────────────────────────────────────────────────────────────────────────────┘
History small multiples (5 → 4 core + "more ▾"), Peers table, Edit peers (chips + Apply as primary)
```

- **Grouped football field** by default. Rows are DCF, Peers (median of the 4 core multiples' 25–75th range), Own history (same), 52-week and Blend; "All 17 rows" is an option. Series colours come from the categorical tokens; blend in ink, not green.
- **In-cell bullet charts** in the multiples table replace two "a – b" text columns. They are inline SVG (no ECharts instance per row).
- Caveat paragraph → `<Term>`s on "EV" (lease treatment) and "Peer set", plus a "Methodology" link.

### 6.6 Watchlist (depends on persistence, plans 01–03)

```
┌ Watchlist (12) ───────────────────────────────────── [+ Add ticker]  [Columns ▾]  ⤓ CSV ┐
│ Ticker  Name          Price    Value(base)  Verdict           P(value>price)  Δ value 30d  5y │
│ KO      Coca-Cola     $62.10   $71.40       ◆ Undervalued +15%    68%          +$1.20 ▲  ▁▂▃▅ │
│ COST    Costco        $910     $640         ▲ Overvalued −30%     12%          −$8.00 ▼  ▃▅▆▇ │
│ AAPL    Apple         $270     $147         ▲▲ Overvalued −46%     0.2%         ±0        ▂▄▆█ │
│ sort ▾ by verdict · filter [Undervalued] [Fair] [Overvalued] · stale ⟳ 3 need refresh       │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

- Verdict cells use the pill (icon + text + tint), so the colour is never the only signal. Sorting is `aria-sort`. "Δ value 30d" links to "why did it move" (ideas.md A).
- Mobile: a card list with ticker, verdict pill and value vs price `RangeBar`. Swiping is avoided; a ⋯ menu holds actions.

### 6.7 Compare (2–4 tickers)

```
┌ Compare  [AAPL ×] [MSFT ×] [GOOGL ×] [+]                       Normalise: (•) value / price ┐
│ Verdict        ▲▲ Overvalued −46%     ▲ Overvalued −22%       ● Fair +4%                       │
│ Value range    ├──▮▮▮▮──┤      │      ├────▮▮▮▮▮──│──┤        ├───▮▮▮│▮▮▮───┤                    │
│ (axis = value ÷ price, 1.0 = price; same scale for all)                                       │
│ Odds (MC)      0.2%                   18%                     52%                             │
│ Price implies  growth 22% (you 7%)    growth 14% (you 11%)    growth 9% (you 10%)             │
│ Key drivers    g 7% · m 34% · WACC 9.6%   g 11% · m 44% · 8.9%   g 10% · m 31% · 9.1%           │
│ P/E vs peers   ◆ above 75th           ◆ upper half            ◆ median                        │
│ TV share       54%                    61%                     58%                             │
└───────────────────────────────────────────────────────────────────────────────────────────────┘
```

- The **value/price normalisation** is the key design move: it puts different-priced stocks on one axis, where 1.0 is the price. The same idea backs a "peer-implied expectations" chart (ideas.md C): one dumbbell per peer, market-implied growth vs historical growth.
- Uses existing endpoints (company + valuation per ticker). No persistence needed, so it can ship before Watchlist.

### 6.8 Mobile (390 px) patterns

```
┌──────────────────────────┐
│ ◆ Mosa         🔍   ☰    │
│ AAPL  Apple  $270.40      │
│ ▲ OVERVALUED              │
│ Value $147 · −46%         │
│ ├─▮▮▮▮▮│▮▮▮▮┤ · · · · ▲    │
│ [Summary][DCF][Risk][Peers]│ ← 4 tabs fit at 13–14px; Financials in ☰ until live
│ …tab content…             │
│                           │
├──────────────────────────┤
│ $147 ▲ −46%  [Edit assumptions ▲] │ ← sticky bottom bar; opens bottom sheet
└──────────────────────────┘
```

- **Results first everywhere.** Assumptions (DCF) and distributions (Risk) live in a bottom sheet with the five key drivers at the top. The sheet's header shows the live value so users see the effect while dragging, the main benefit of the side panel on desktop.
- Heatmap: 5×5 around the base on `< md` with "Show full grid". Football field: grouped mode only. Tornado: labels above bars. Forecast table: "Compact" by default.
- Touch: 44 px targets under `@media (pointer: coarse)`. Number inputs use `inputmode="decimal"` (already present) and are 16 px+ to avoid iOS zoom.

---

## 7. Chart guidance for ECharts

### 7.1 Infrastructure (`web/src/theme.ts`)

1. **One registered theme per colour scheme**, built from tokens: `echarts.registerTheme('mosa-light', buildTheme(readTokens()))`. It sets the text style (Inter, 12 px minimum, `--text-3`), axis lines (`--border`), split lines (`--border` at 60%), the tooltip (surface, `--border-strong`, `--r-md`, level-2 shadow, `--fs-small`) and the categorical palette. Components then stop restating `axisLabel: { color: t.muted }` in every option (≈30 repetitions today). `useEChart` re-inits on theme change.
2. **Import `AriaComponent`** and set `aria: { enabled: true, decal: { show: userPrefersPatterns } }`. ECharts generates a text description and decal patterns. Add a "Patterns" toggle in settings, on by default under `forced-colors` or `prefers-contrast: more`.
3. **Import `LegendComponent`, `DataZoomComponent`, `CustomChart`** as needed. Keep the tree-shaken `echarts/core` approach. **Code-split** charts by tab via `React.lazy` so `/` does not load ECharts. This addresses the 940 kB bundle and the hidden `chunkSizeWarningLimit` (BRIEF).
4. `ChartFrame` wraps every chart. It gives: a `<figure>` with `<figcaption>` (title, caption), a generated **summary sentence** (e.g. "Price $270 is above every simulated value except 0.2%"), a **"Table" toggle** rendering the same data with `DataTable`, a skeleton while loading, and an error with retry. `role="img"` moves to the canvas, with `aria-describedby` pointing at the summary.
5. `animation: false` stays the default (it is already set everywhere; good for live recompute). Use `animationDurationUpdate: 150` only for the stale → fresh transition, and only without reduced motion.

### 7.2 Per-chart specification

| Chart | Type | Encoding rules | Fixes |
|---|---|---|---|
| Price vs value | line + markArea + markLine | Price line: `--price` 1.5 px, end label "Price $270". Value: `--brand` 2 px solid. Bear/bull: `--text-3` dashed. Band: `--brand` at 10% (light) / 14% (dark). Drop the duplicate "Base" label when scenario = base. Optional `dataZoom` slider (1y/3y/5y/max chips). | O2 |
| Value range (hero) | inline SVG `RangeBar` | bear–bull bar in `--brand` 25%, base tick `--brand`, price triangle `--price`. If the price is off-scale, use an arrow with a label. | C1 |
| Implied vs yours | dumbbell (custom or scatter + line) | "yours" dot `--brand`, "market" dot `--price`, connector `--border-strong`. Ratio label at the right. Unsolved rows as text. | F8 |
| Sensitivity | heatmap | 7-step diverging ramp centred at upside 0. `visualMap` shown as a compact horizontal legend ("cheaper ← price → dearer"). Label colour via `onColor`. Base cell: 2 px `--text` border + ◉ glyph in the label. Clickable cells get the pointer cursor and a hover border. | F9, F10 |
| MC histogram | bar on a **value** x-axis (`type: 'value'`, bars as `[mid, count]` with `barWidth` from bin width) | neutral bars, under-tint area right of price, markLines P10/P50/P90 (dotted `--text-3`), DCF (`--brand`), price (`--price`). Off-scale price arrow via `graphic`. Tooltip "$141–$146: 4.9% of draws". | M2, M3 |
| Tornado | stacked bar (existing technique) | low/high inputs = `--text-3` / `--brand` + decal. Sort by variance share. Share in a separate right column (rich text). Mobile: labels above bars (`yAxis.axisLabel.inside` or a `graphic` text). | M4 |
| Football field | stacked bar + scatter ticks (existing) | categorical tokens. Grouped mode by default. Price: `--price` 1.5 px solid; Blend: ink dashed. Direct labels on Blend and Price; legend below with series shape samples. | R1, R2 |
| History small multiples | line + markArea + markLine + scatter (existing) | good as is. Use the theme. Band `--brand` 10%. 4 per row max on xl, 2 on md, 1 on sm. Shared y-format. Link hover across charts (`echarts.connect`) by date. | R4 |
| Waterfall (new) | stacked bar with a transparent base | positives `--brand`, deductions `--text-3`, totals `--text`. Values labelled on bars. | F7 |
| MC input sparkline (new) | inline SVG path from the pdf | 120×28, `--brand` stroke, clamp ticks. | M5 |
| Fan chart (ideas.md D) | line + stacked areas | P10–P90 band 12%, P25–P75 20%, median `--brand`. Needs per-year MC percentiles from the API. | later |

General rules: minimum label 12 px. Number formats from `format.ts` only, with thousands separators. Note: `fmtUsd` (`format.ts:9`) uses `toFixed`, so a $4,512 share price renders as "$4512.00"; switch to `Intl.NumberFormat` currency. Prefer direct labels over legends for ≤ 5 series. Tooltips must never be the only way to read a value: the table toggle covers keyboard and screen-reader users.

---

## 8. Explainability and education patterns

### 8.1 Glossary as data (`web/src/glossary.ts`)

```ts
export interface GlossaryEntry {
  id: GlossaryId              // 'wacc' | 'terminal_value' | 'margin_of_safety' | ...
  term: string                // "WACC"
  short: string               // one line, ≤ 120 chars, shown in the popover header
  long?: string               // 2–4 sentences
  formula?: string            // "WACC = E/V · Re + D/V · Rd · (1 − t)"
  example?: (ctx: TermContext) => string  // filled with live numbers
  why: string                 // why it matters for the verdict
  learnMore?: string          // docs/models/... anchor
}
export interface TermContext { ticker: string; values: Readonly<Record<string, number | null>> }
```

Initial entries (≥ 25): margin of safety, upside, intrinsic value, DCF, FCFF, NOPAT, EBIT margin, WACC, cost of equity (CAPM), beta, equity risk premium, risk-free rate, terminal value, Gordon growth, exit multiple, mid-year convention, SBC treatment, NWC, reverse DCF, scenario (bear/base/bull), probability-weighted value, Monte Carlo, percentile, P(value > price), tornado/variance share, correlation, each multiple (P/E, EV/EBITDA, …), n/m, peer set, own history percentile, TV share, data notes.

Example: **WACC**. Short: "The return investors demand for funding the business, used to discount future cash flows." Example: "For Apple: 4.3% risk-free + 1.10 × 5.0% equity premium → cost of equity 9.8%; with 3% debt at 4.5% pre-tax → WACC 9.62%." Why: "+1 pt of WACC cuts Apple's value by about $20/share (see the sensitivity grid)."

### 8.2 `<Term id="wacc">WACC</Term>`

- Renders the label with a dotted underline and an ⓘ `IconButton` (24 px). Click, tap or Enter opens an `InfoPopover` (portal; Popover API with an anchor-positioning fallback). Esc closes it. Hover opens it after 300 ms on fine pointers only. It contains short, the live example, formula, why, and "Learn more →" to `/glossary#wacc`.
- Replaces `.tip` in `SliderField` and every hand-written caption. Provenance ("3y revenue CAGR 4.1%…", from `default_provenance`) moves into the same popover under "**Where this default comes from**", so users get *what it is*, *why this number*, and *what changing it does* in one place.

### 8.3 Plain-language summaries (templated, not LLM)

`web/src/narrative.ts` builds pure, tested sentences from results:
- Hero: "Our base value is $147, 46% below the $270 price. Even the bull case ($207) is below the price."
- Reverse DCF: "To justify $270, revenue would need to grow 22.5% next year (you assume 7%), or investors would need to accept a 6.4% return (you use 9.6%)."
- MC: "In 0.2% of 10,000 simulated futures the value exceeds the price."
- Peers: "AAPL trades at 38.9× earnings, above 75% of its peers and at a 10-year high for itself."
Each sentence carries `<Term>`s, and the hero sentence doubles as the polite live-region announcement after recomputes.

### 8.4 Onboarding

- **First company visit**: a dismissible 3-step coach mark (Value range → What you must believe → Edit a key driver). Stored in localStorage (`mosa.onboarded=1`). It can be re-opened from ☰ → "How Mosa works".
- **Assumption change feedback**: after the first edit, a one-time inline hint near the result bar: "Value updated. ↺ resets a field to the Base scenario."
- **Guardrails as teaching**: when a value hits a bound (`bounds.ts`), show "Max 4.3%: terminal growth can't exceed the risk-free rate (otherwise value is infinite)" instead of clamping silently. Today, typing 5 clamps to 4.3 with no message, as observed.

### 8.5 Data notes in plain language

Map the `data_quality.field` keys to human copy and the affected outputs, e.g. `ttm_da_from_fy` → "Depreciation for the last 12 months was taken from the annual report, so EV/EBITDA may be slightly off. Affects: Peers → EV/EBITDA." Store the map next to the glossary. Severity words: info → "Note", warn → "Check", critical → "Unreliable".

---

## 9. States: empty, loading, error, stale

| State | Today | Proposed |
|---|---|---|
| First visit, no recents | blank page | tagline, "Try AAPL · KO · COST", how-it-works strip |
| Search, no matches | "No matches" | "No US-listed match for 'xyz'. Mosa covers SEC filers with XBRL data. Try the company name." |
| Company loading | single spinner line | **Skeleton** of the header + hero + tabs; staged messages on a timer (0 s "Reading SEC filings…", 3 s "Fetching 5y prices…", 6 s "Computing scenarios…"); real progress later via SSE |
| Relative first load (~10 s) | spinner text | skeleton football field + "Finding peers (≈10 s, cached afterwards)" with a determinate-looking bar keyed to elapsed time |
| Unsupported (bank/REIT) | one amber pill | explain why in one sentence + "What you can still see": price chart, multiples vs peers (if `/relative` supports them), link to the residual-income spec / issue; "Notify me" when persistence exists |
| Unknown ticker | red banner + Retry (Retry is pointless for a 404) | "We couldn't find ZZZZ" + search field pre-filled + suggestions; no Retry on a 404 |
| Network/5xx | banner + Retry | same, with "Retry" plus "Details" (status, time) |
| Validation 422 | banner with raw keys | inline field error + banner with human labels + "Reset this field" action |
| Stale results | 60% opacity | 60% opacity **plus** a small "Updating…" chip in the result bar; announced only when done |
| MC stale | warn banner with long text | the result bar shows "Odds out of date · [Re-run]"; the banner stays short |
| Chart error | none (blank) | `ChartFrame` error with retry |

---

## 10. Phasing, priorities and effort

P0 = wrong or misleading information, or an a11y blocker. P1 = core UX. P2 = significant improvement. P3 = later or dependent.

### Phase 1: foundations and correctness (≈2 weeks)

| Item | Pri | Effort |
|---|---|---|
| Token layer (`tokens.css`), contrast-safe palette, `--border-strong`, theme toggle | P0 | S |
| Valuation semantics: blue/orange verdict tokens; neutral reverse-DCF Δ; rename "Blended" ×2 | P0 | S |
| Heatmap legend, diverging ramp centred on price, per-cell label contrast | P0 | S |
| Accessible `Term`/`InfoPopover` replacing `.tip` (fixes the clipped tooltip) | P0 | S |
| Tabs as routes + APG tabs + default to Summary + `document.title` + focus on navigation + skip link | P1 | S |
| Target sizes (IconButton 24 px), slider `aria-valuetext`, table `scope`, live-region announcements | P1 | S |
| Fixture consistency + `?fixture=` states for review | P1 | S |
| `Intl` currency formatting in `format.ts` | P2 | S |

### Phase 2: verdict and explanation (≈2–3 weeks)

| Item | Pri | Effort |
|---|---|---|
| Summary tab with verdict hero, RangeBar, lenses, "what you must believe" dumbbell | P1 | M |
| `glossary.ts` (25+ entries) + `narrative.ts` sentences + plain-language data notes | P1 | M |
| DCF workspace re-order, key drivers vs advanced groups, bound messages, Custom status chip | P1 | M |
| Mobile: sticky result bar + bottom sheet for assumptions/distributions, results first | P1 | M |
| Skeletons and the improved empty/error/unsupported states | P2 | S |
| Search combobox with support hints (API field `supported`) | P2 | S |

### Phase 3: charts and analysis screens (≈2–3 weeks)

| Item | Pri | Effort |
|---|---|---|
| ECharts registered themes + AriaComponent decals + `ChartFrame` with table toggle + lazy-loaded charts | P1 | M |
| Risk tab story (value-axis histogram, off-scale price marker, neutral tornado, distribution sparklines, drawer editor) | P2 | M |
| Peers tab: grouped football field, in-cell bullet charts, categorical tokens | P2 | M |
| Value-build waterfall; sensitivity axis picker (with backend fix) | P2 | S |

### Phase 4: multi-company (depends on persistence from other plans)

| Item | Pri | Effort |
|---|---|---|
| Compare view (no persistence needed) | P2 | M |
| Watchlist table + mobile cards (needs persistence) | P3 | M |
| Shareable URL state for assumptions | P2 | S |
| Onboarding coach marks | P3 | S |

### Success measures

- A first-time user can say, within 10 s of the Summary loading, whether the stock is cheap and by how much. Test with 5 people using the fixture build.
- axe-core shows 0 serious/critical violations on `/`, `/c/AAPL/*` (add `@axe-core/playwright` to a CI smoke test).
- At 390 px, the first result value is visible without scrolling on every company tab.
- Lighthouse a11y ≥ 95. The initial JS for `/` is under 250 kB gzip once ECharts is split out.
