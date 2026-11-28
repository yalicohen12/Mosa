---
version: alpha
name: Mosa
description: A calm, paper-and-ink valuation workbench for one self-hosting investor who wants to know what a US large or mid cap is worth and how wrong that estimate could be.
colors:
  primary: "oklch(0.488 0.083 178.1)"
  light:
    canvas: "oklch(0.984 0.002 95)"
    surface: "oklch(1 0 0)"
    surface-2: "oklch(0.968 0.002 95)"
    surface-3: "oklch(0.926 0.004 95)"
    border: "oklch(0.872 0.005 95)"
    border-strong: "oklch(0.584 0.007 95)"
    text: "oklch(0.206 0.012 95)"
    text-muted: "oklch(0.48 0.01 95)"
    accent: "oklch(0.488 0.083 178.1)"
    danger-fg: "oklch(0.52 0.19 27)"
    warning-fg: "oklch(0.51 0.11 65)"
    success-fg: "oklch(0.49 0.13 150)"
    info-fg: "oklch(0.5 0.14 250)"
    on-accent: "oklch(1 0 0)"
    val-under: "oklch(0.5 0.14 250)"
    val-over: "oklch(0.52 0.14 48)"
  dark:
    canvas: "oklch(0.178 0.004 95)"
    surface: "oklch(0.215 0.005 95)"
    surface-2: "oklch(0.252 0.005 95)"
    surface-3: "oklch(0.294 0.006 95)"
    border: "oklch(0.358 0.007 95)"
    border-strong: "oklch(0.601 0.008 95)"
    text: "oklch(0.958 0.004 95)"
    text-muted: "oklch(0.786 0.008 95)"
    accent: "oklch(0.777 0.063 178.1)"
    danger-fg: "oklch(0.808 0.109 25)"
    warning-fg: "oklch(0.828 0.14 80)"
    success-fg: "oklch(0.778 0.15 150)"
    info-fg: "oklch(0.793 0.109 250)"
    on-accent: "oklch(0.178 0.004 95)"
    val-under: "oklch(0.793 0.109 250)"
    val-over: "oklch(0.798 0.135 55)"
typography:
  hero:
    fontFamily: system-ui
    fontSize: 2rem
    fontWeight: 600
    lineHeight: 1.1
  kpi:
    fontFamily: system-ui
    fontSize: 1.5rem
    fontWeight: 600
    lineHeight: 1.15
  title:
    fontFamily: system-ui
    fontSize: 1.125rem
    fontWeight: 600
    lineHeight: 1.3
  heading:
    fontFamily: system-ui
    fontSize: 0.875rem
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: system-ui
    fontSize: 0.875rem
    fontWeight: 400
    lineHeight: 1.45
  meta:
    fontFamily: system-ui
    fontSize: 0.75rem
    fontWeight: 400
    lineHeight: 1.35
    letterSpacing: 0.01em
rounded:
  xs: 4px
  sm: 6px
  md: 8px
  lg: 12px
  xl: 16px
spacing:
  "1": 4px
  "2": 8px
  "3": 12px
  "4": 16px
  "5": 24px
  "6": 32px
  "7": 48px
  "8": 64px
components:
  button-primary:
    backgroundColor: "{colors.light.accent}"
    textColor: "{colors.light.on-accent}"
    rounded: "{rounded.sm}"
  card:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.md}"
  verdict-chip-under:
    backgroundColor: "color-mix(in oklab, {colors.light.val-under} 10%, {colors.light.surface})"
    textColor: "{colors.light.val-under}"
    rounded: "{rounded.xs}"
---

<!--
  DRAFT v2.0.0 (proposal, 2026-11-21). Replaces the hex-based "Analyst's Ledger" DESIGN.md v1.
  Front matter = theme.mjs design-md output (tokens/design-md-frontmatter.md) + the verified Mosa valuation roles.
  Regenerate: node <design-system skill>/scripts/theme.mjs --config design/theme.json --out design/tokens --format css,tailwind,shadcn,dtcg,design-md,report
  Verify domain roles: node design/scripts/verify-mosa-roles.mjs <design-system skill>/scripts/theme.mjs
  Read this file before every UI change. Open work goes in GitHub issues, not here.
-->

# Design System: Mosa

## Overview

Mosa is a workbench for one person (ADR 012, single user per install) who is deciding whether a US large or mid cap is cheap or dear and, more importantly, how far wrong that estimate could be before it costs money. They come with a ticker and a question, read one answer, then dig into the assumptions behind it. The tool must feel like a well-kept ledger: quiet, exact, honest about uncertainty, never promotional. It describes (Undervalued / Fair / Overvalued); it never instructs (no buy/sell, ADR on positioning).

**Creative north star: "The Analyst's Ledger."** Warm paper, ink, hairline rules, figures that line up. Colour is spent only where it carries meaning.

- **Profile:** Finance (dashboard-ui `found-domain-profiles.md` → design-system `dsfound-domain-profiles.md`), with the analytics density axis.
- **Evidence for the profile:** (1) the output is a money judgement where a wrong read costs money, so floors are raised (contrast 60) and decoration is banned on the verdict; (2) sessions are deep work, desktop-first with phone look-ups, on dense tables (forecast, bridge, peers), so tabular figures everywhere and a compact option; (3) a long-horizon decision, so no daily red/green and no live-ticker motion (`ref-investing-valuation-tools.md`); (4) US locale, so green-up convention for money direction, but valuation uses blue/orange so it is colour-blind safe and never confused with direction.
- **Modifiers:** *large dataset* (forecast and financials tables: compact density available, tabular numbers everywhere). Not real-time; not a regulated money action (no trades).
- **Token set version:** 2.0.0 (major: hex → OKLCH roles; shadcn names kept as aliases, `--undervalued`/`--overvalued`/`--pos`/`--neg`/`--heat-under`/`--heat-over`/`--chart-line` deprecated).

### Design brief

- **Why would someone open this?** They saw a price (a headline, a watchlist move, an idea) and ask "is this cheap or dear against what the business can earn, and what would have to be true for the price to be right?"
- **How do they actually use it?** Alone, in sessions of 10–40 minutes at a desk (1440 px), dragging assumptions and reading tables; and occasional 1-minute phone checks (390 px) of a saved company. Return visits are weekly, not intraday.
- **What would they want to know next?** "How wrong could I be?" (bear/bull, sensitivity, Monte Carlo odds), then "which assumption matters most?" (drivers → Edit opens the field), then "where does this number come from?" (provenance to EDGAR). So the verdict links to drivers, drivers to the assumption editor, every value to its source.
- **What are we leaving out?** Intraday prices and red/green daily change; buy/sell language and price targets; social, sharing feeds, AI narrative (ADR 015); a "terminal" aesthetic (dense dark chrome, all-caps, monospace everything) whose only purpose is to signal professionalism; brand colour on chrome; gradients, glass and resting shadows on data. Trade-off accepted: the app looks plainer than finance apps that sell excitement.
- **Who carries the complexity?** The system: it picks the theme for the whole page (no per-region theme), resolves chart colours from the same tokens as the page, formats every number through one formatter, and states ranges instead of one number. Cost: a shared theme store for ECharts (#149) and one verifier script for the domain roles.

| Borrowed pattern | Why it exists in its source | Does the reason hold here? | Decision |
|---|---|---|---|
| Dark "instrument panel" company page (Bloomberg / trading terminals) | All-day use in dim trading rooms; dense real-time streams; brand signal of expertise | No: weekly, long-horizon, single user; the user's OS theme already expresses their light preference; it causes DR-MIXED-THEME (11) and DR-CANVAS-INK (28) | Drop as a forced theme. Keep its useful parts (density, tabular figures) via `data-density="compact"` |
| Monospace for all figures, table labels and `strong` | Terminals have no proportional fonts; code alignment | No: system-ui has tabular lining figures; mono widens tables and makes prose labels ("Σ PV of FCFF") read like code | Tabular sans for figures; mono only for tickers, us-gaap tags, keys |
| Uppercase tracked section labels and tabs | Terminal/aviation panels at a distance | Partly: a short eyebrow is fine; uppercase 11–12 px tabs and h3 reduce legibility below the 12 px floor | Sentence case headings; uppercase only on ≤ 3-word eyebrows at ≥ 12 px with 0.04em |
| Snowflake / score glyphs (Simply Wall St) | Compare many securities at icon size | Partly, for quality scores in a list | Allowed only with numbers beside them |
| Three-state theme toggle (System / Light / Dark) | Users in changing light need an override of the OS | Yes: one person, several rooms and devices | Adopt in Settings, stored as the choice ("system"), applied before first paint |
| Red / green for up / down | Market convention for direction | Only for direction, which Mosa rarely shows | Direction = neutral ink + ▲▼; valuation = blue / orange; red = error only |

### Principles

1. **The answer first, the uncertainty second, the working third.** Layer 1 shows value, price, margin of safety, verdict and range; the rest is one click away (found-progressive-disclosure).
2. **One theme per page, chosen by the user or the OS.** No region overrides the theme (style-theme-consistency).
3. **Colour means something or it isn't there.** Brand teal = interactive and "your value". Blue / orange = valuation against the price. Amber = data caveat. Red = error. Everything else is ink and paper.
4. **Ranges over points.** Bear/base/bull, bands and distributions are first-class marks, drawn neutral, not judged.
5. **Every figure is tabular, signed with a true minus, and traceable to a source.**
6. **Floors are not negotiable.** WCAG 2 4.5:1 text and 3:1 non-text, APCA Lc 75/60/30, 12 px minimum text, 24 px targets (44 px on coarse pointers).

## Colors

- **Neutrals:** warm paper (hue 95, tint 0.6). Canvas is a touch darker than cards so cards lift by tone plus a hairline, not shadow.
- **Accent (brand teal, from `#0f6b5c`):** links, primary button (one per view), focus ring, selected tab/segment, "Mosa value" mark. Never on panels, rails, headers or section backgrounds.
- **Valuation (domain roles, `mosa-roles.css`):** `--val-under` blue, `--val-over` orange, `--val-fair` muted ink, each with an `-bg` chip tint. Used for the verdict chip, the value-vs-price colour of a mark, heat cells and the MC histogram split. Never for scenarios, peers, deltas or decoration.
- **Direction:** `--neutral-delta` + ▲/▼ glyph and signed number. Not coloured by default. `data-money="red-up"` is kept for completeness but there is no up/down money colour in the product today.
- **Status:** `--danger-fg` (errors and destructive actions only), `--warning-fg` (data caveats, stale data), `--info-fg` (notices). Each pairs with an icon and words.
- **Heat ramp (sensitivity grid, watchlist heat):** 7 steps `--heat-under-3 … --heat-mid … --heat-over-3`, centred on the price; further from price = further in lightness from the surface in both themes; labels pick `--text` or white per cell (verified ≥ 4.5:1 for every cell).
- **Chart series:** `--series-price` ink, `--series-value` accent, `--series-scenario` muted dashed, `--series-peers` violet, `--series-history` grey-violet, `--series-range` data grey (area only). Max 6 series per chart. Verified ≥ 3:1 / Lc 30 on canvas and surface and ΔE_OK ≥ 10 under normal, protan and deutan simulation (Machado 2009), with the accepted exceptions in Deviations D3.

## Typography

- **Family:** platform sans (`system-ui, -apple-system, "Segoe UI", Roboto`) for everything, including figures, with `font-variant-numeric: tabular-nums lining-nums`. No web font: self-hosted, offline-capable, and SF / Segoe / Roboto all ship `tnum`. The generator's Inter default is overridden (Deviation D2).
- **Mono:** `ui-monospace` only for tickers in the palette, us-gaap tags, keyboard hints and code. Not for table bodies, KPI values or `strong`.
- **Scale (6 steps, rem, root 100%):** meta 12 · body 14 · heading 14/600 · title 18 · kpi 24 · hero 32. Ratio ≈ 1.25 above body. The 157 `text-[…rem]` arbitrary sizes collapse onto these six.
- **Labels:** sentence case. Uppercase allowed only on eyebrows of ≤ 3 words at ≥ 12 px, tracking 0.04em. Tabs are sentence case.
- **Minimum:** 12 px for any text, including chart ticks and the "vs median" sub-labels.

## Layout

- **Spacing:** 4 px base, 8 steps (4, 8, 12, 16, 24, 32, 48, 64). Card padding `--card-pad` 24 / 16 compact; grid gap `--grid-gap` 16 / 12 compact.
- **Density:** comfortable by default (row 40 px). `data-density="compact"` (row 32, card pad 16) on the forecast, financials and peers tables and as a user setting. Density changes spacing, never type size. `pointer: coarse` forces 44 px targets.
- **Grid:** company workspace capped at 1500 px; 176 px rail ≥ 1100 px; 12/8/4 columns at 1056/600 px.

## Elevation & Depth

- Levels: canvas → surface (cards) → surface-2 (wells, hover rows, selected) → surface-3 (menus, popovers) ; sunken for inset areas.
- Light: tone + 1 px `--border`; shadows only on floating layers (`--shadow-md` popover, `--shadow-lg` dialog/sheet). Dark: higher = lighter surface, border kept, shadow optional.
- No gradients on cards or behind marks. Translucent sticky bars use `--glass-tint` with the reduced-transparency fallback.

## Shapes

- Radius base 8 → xs 4 (badges, chips, tooltips), sm 6 (buttons and inputs ≤ 32 px), md 8 (cards, popovers, segmented controls), lg 12 (dialogs, sheets), xl 16 (unused today), full (pills, switch, dots).
- Nested corners: inner = max(2 px, outer − padding − border).
- No global radius override. `rounded-full` stays round in every page.

## Motion

- **Budget: subtle.** Change explanation only: number tween on recompute (`motion/useSpring`, settle response 0.35 s), chart merge-mode tween (`DUR.chart` 220 ms, no entrance animation), press scale .97 (120 ms), one-time verdict flash ≤ 900 ms when the verdict crosses a threshold. No looping, no staged page entrances, no celebratory motion.
- **Tokens:** CSS uses the generated `--motion-dur-*` / `--motion-ease-*`; `--dur-fast` and `--dur-base` alias `--motion-dur-micro` and `--motion-dur-medium`. JS springs stay in `src/motion/tokens.ts`.
- **Theme switch:** a cut (or ≤ 150 ms colour cross-fade); never a slow brightness flip.
- **Reduced motion:** per-component variants; transforms and tweens off, short opacity/colour cross-fades kept. Replace the global `animation-duration: .001ms !important` reset over time (dashboard-ui rubric G5).

## Voice & Content Strategy

Descriptive, never advisory: "Undervalued / Fair / Overvalued", "the price implies…", "Mosa's value". USD with true minus (U+2212), one precision per column, units in the header ("USD millions"), dates ISO-like ("2026-11-21") in tables. Every page carries the not-investment-advice line.

## Components

shadcn/ui (Radix) in `web/src/components/ui`, styled through the shadcn variable names, which are aliases of the roles (`mosa-roles.css`). Key mappings: button primary = `--accent`/`--on-accent`; outline button and inputs = `--surface` + `--border-strong`; card = `--surface` + `--border`, radius md, `--card-pad`; verdict chip = `--val-*` on `--val-*-bg`, radius xs, icon + word; tabs = sentence case, selected = `--accent` underline or `--surface-2` fill with `--text`; charts read `--series-*`, `--chart-*`, `--heat-*` through the shared theme store resolved from the chart's container.

## Do's and Don'ts

- Do let the OS or the Settings toggle choose one theme for the whole page, portals included.
- Do resolve ECharts colours from the chart container's computed style and repaint on theme change.
- Do draw bear/bull and scenarios neutral (muted, dashed) and label them directly.
- Do use `--val-*` only to say what the price means against Mosa's value.
- Don't force a dark (or light) region inside a page, or style by class-name substring selectors.
- Don't use the accent for "fair", for scenario chips' fill, or for panel chrome.
- Don't put raw hex, `rgb()` or `oklch()` in components; add a role or record a deviation.
- Don't go below 12 px, and don't uppercase anything longer than three words.

## Generator inputs

| Input | Value | Why |
|---|---|---|
| hue | 95 | the warm-paper neutral Mosa already has (`#f7f7f4` = oklch 0.975 0.004 106) |
| tint | 0.6 | barely warm: paper, not beige; keeps text greys neutral |
| accent | `#0f6b5c` (oklch 0.474 0.083 178) | existing brand teal; calm, not a "finance blue" that would collide with undervalued |
| contrast | 60 | finance profile (errors cost money) |
| density | comfortable | deep-work sessions; compact as override |
| radius | 8 | integer scale 4/6/8/12/16 that keeps today's 6 px controls (finance profile says 6; Deviation D4) |
| lockAccent | false | generator may nudge the accent per theme (light 0.488, dark 0.777) |
| highContrast | true | `prefers-contrast: more` themes emitted |

Command: `node <skill>/scripts/theme.mjs --config design/theme.json --out design/tokens --format css,tailwind,shadcn,dtcg,design-md,report`
Report: 300 pairs verified, 9 lightness adjustments, 11 gamut-mapped colours, 0 failures. Domain roles: `verify-mosa-roles.mjs` all checks pass (with D3 recorded).

## Stack mapping

- **Stack:** Tailwind v4 (`@theme inline`) + shadcn/ui (new-york, cssVariables) + ECharts (canvas).
- **Loaded files:** `design/tokens/tokens.css` → `design/mosa-roles.css` (aliases, domain roles, `@theme inline`). The generated `shadcn.css` is NOT loaded (its `--accent` collides with the role); the generated `tailwind.css` is not loaded either, because `mosa-roles.css` keeps Mosa's utility names.
- **Aliases:** `--background`→canvas, `--foreground`→text, `--card`→surface, `--popover`→surface (dark: surface-2), `--primary`→accent, `--muted`/`--secondary`→surface-2, `--muted-foreground`→text-muted, `--input`→border-strong, `--ring`→focus-ring, `--destructive`→danger-fg, `--warn`→warning-fg; Tailwind `bg-accent`→surface-2.
- **Gaps filled in `mosa-roles.css`:** valuation roles, heat ramp, series roles, Mosa type roles.
- **ECharts:** `theme.ts` reads `--series-*`, `--chart-*`, `--heat-*`, `--val-*`, `--text*`, `--surface`, resolved through a probe element (OKLCH → rgb) inside the chart container; repaints on `data-theme` mutation and `prefers-color-scheme` change (#149, #191).

## Page overrides

| Scope | Change | Reason |
|---|---|---|
| `/c/:ticker/financials`, forecast table, peers table | `data-density="compact"` on the table region | large-dataset modifier: 13-column forecast fits 1440 px without horizontal scroll |
| Share card image (`shareCard.ts`) | renders its own light or dark palette from the roles at export time | an exported PNG has no CSS; it must not follow the page |
| `/methodology`, `/glossary` | measure 65ch, body 1rem | long-form reading; density never changes type elsewhere |
| None | no page forces a theme | Principle 2 |

## Deviations

| ID | What | Where | Why | Agreed by | Revisit |
|---|---|---|---|---|---|
| D1 | A hand-written colour file beside the generator output | `design/mosa-roles.css` | theme.mjs has no input for domain roles (valuation, heat ramp, series); the file is verified by `verify-mosa-roles.mjs` in CI | pending | when theme.mjs gains custom roles |
| D2 | System font instead of the generator's Inter | `mosa-roles.css` `--font-sans` | self-hosted, no font download; platform fonts have `tnum` | pending | 3.0.0 |
| D3 | Two chart pairs below ΔE_OK 10 under CVD simulation: value (teal) vs undervalued (blue) under tritan (3.7 light / 4.2 dark), value vs overvalued under protan (9.99 light) | charts | the brand teal and the valuation pair are both fixed by meaning; mitigated: the value is always a solid line with dots and a direct label, valuation colour is only chips, bands and cells | pending | next chart review |
| D4 | Radius base 8 instead of finance profile 6 | theme.json | an integer scale (4/6/8/12/16) whose sm step equals today's 6 px controls | pending | — |

## Decision log

| Date | Version | Decision | Reason |
|---|---|---|---|
| 2026-11-20 | 1.0.0 | "Analyst's Ledger" hex tokens; company page `.co-panel` dark instrument theme | earlier design pass |
| 2026-11-21 | 2.0.0 (proposed) | OKLCH roles from theme.mjs (finance profile); `.co-panel` forced theme removed; one theme per page with System/Light/Dark toggle; valuation, heat and series roles; 6-step rem type scale | gate: DR-MIXED-THEME 11, DR-CANVAS-INK 28, DR-CONTRAST 16 all trace to the forced panel theme; 157 arbitrary font sizes |
