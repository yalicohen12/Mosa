---
name: Mosa
description: A calm, paper-and-ink valuation tool where colour is reserved for what the price means.
colors:
  ledger-teal: "#0f6b5c"
  ledger-teal-night: "#4fc3ad"
  undervalued-blue: "#1c5fb8"
  overvalued-orange: "#b4470c"
  warning-amber: "#8a5a00"
  error-red: "#b42318"
  warm-paper: "#f7f7f4"
  card-white: "#ffffff"
  ink: "#16191c"
  pencil-grey: "#61676e"
  ledger-rule: "#e2e0d8"
  control-edge: "#80868d"
  night-ground: "#111417"
  night-card: "#181c20"
typography:
  body:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.45
  title:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "0.95rem"
    fontWeight: 600
  label:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif"
    fontSize: "0.82rem"
    fontWeight: 500
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  card: "10px"
spacing:
  sm: "8px"
  md: "12px"
  lg: "16px"
components:
  button-primary:
    backgroundColor: "{colors.ledger-teal}"
    textColor: "{colors.card-white}"
    rounded: "{rounded.md}"
    height: "32px"
    padding: "0 12px"
  button-outline:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "32px"
    padding: "0 12px"
  card:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.card}"
    padding: "14px 16px"
  badge-warn:
    backgroundColor: "#fbf0d9"
    textColor: "{colors.warning-amber}"
    rounded: "999px"
    padding: "1px 8px"
---

# Design System: Mosa

## Overview

**Creative North Star: "The Analyst's Ledger"**

Mosa looks like a well-kept ledger: a warm off-white page, white cards ruled with a hairline, system type and numbers that line up in columns. It is a tool people work in, so it stays quiet and lets the figures speak. Colour is spent only where it carries valuation meaning.

The system is restrained and exact. Controls are compact, radii are small, there is no ornament, and every number uses tabular figures. Light and dark themes come from one token set and follow the system preference.

**Key Characteristics:**
- Flat and bordered; depth comes from tone and a 1px rule, not shadow.
- Colour is semantic: teal = interactive or "your value", blue = undervalued, orange = overvalued, amber = data warning, red = error only.
- Tabular figures everywhere numbers appear.
- Motion is opacity and transform only, and it collapses under reduced motion.

## Colors

A warm neutral ground with one teal accent and a blue/orange pair that always means cheap/dear. Never red/green for value.

### Primary
- **Ledger Teal** (#0f6b5c, night #4fc3ad): interactive controls, links, focus rings, and "your value" marks. Used sparingly; its rarity is what makes an interactive element findable.

### Secondary
- **Undervalued Blue** (#1c5fb8): value above price; verdict chips and heatmap low end (tint #a9c3e8).

### Tertiary
- **Overvalued Orange** (#b4470c): value below price; verdict chips and heatmap high end (tint #f2be9c).

### Neutral
- **Warm Paper** (#f7f7f4): page ground.
- **Card White** (#ffffff): cards and popovers.
- **Ink** (#16191c): primary text.
- **Pencil Grey** (#61676e): secondary text; passes 4.5:1 on paper.
- **Ledger Rule** (#e2e0d8): card borders and dividers.
- **Control Edge** (#80868d): input and outline-button boundaries, held at 3:1 or better.
- **Warning Amber** (#8a5a00) on **#fbf0d9**: data-quality caveats.
- **Error Red** (#b42318): errors only, never valuation.

### Named Rules
**The Meaning-Only Colour Rule.** Blue and orange appear only to say "cheap" or "dear" against the price. Decorative use is forbidden.

**The Error-Only Red Rule.** Red never describes a valuation. An overvalued stock is orange, not red.

## Typography

**Body Font:** system-ui (with -apple-system, Segoe UI, sans-serif)

**Character:** A neutral platform sans that disappears behind the numbers. Hierarchy comes from weight and size, not from a second family.

### Hierarchy
- **Title** (600, .95rem): card and section headings.
- **Body** (400, 15px, 1.45): all running text. Keep prose to about 80ch (the footer uses `max-w-[80ch]`).
- **Label** (500, .82rem): small controls and chart axis text (charts use 11px).
- **Figures** (tabular-nums): every price, percentage and multiple.

### Named Rules
**The Aligned Figures Rule.** Any number that can sit in a column or animate uses `tabular-nums`.

## Layout

The company page is a workspace capped at 1500px. A 176px left rail carries the ticker, the live verdict and three views: Valuation, Monte Carlo and Relative. The Valuation view is layered: the first screen is only the answer (three stat tiles, the verdict, one sentence, the price-vs-value chart, the three drivers), then four sub-tabs hold the working (Value, Risk and odds, Earnings and returns, My notes) and the assumption sliders open in a right-hand drawer. Monte Carlo, Relative, Financials and Quality are full-width views. Below 1100px the rail becomes a scrolling top row; on a phone the assumptions open in a bottom Sheet. The old `/summary`, `/overview` and `/dcf` routes all land on Valuation. Spacing runs on a 4px base, with 8, 12 and 16px as common steps. Every page, the company page included, follows the one theme the user chose (System, Light or Dark); no region forces its own theme (ADR 032). The dark instrument-panel region that the company page used to force was removed in #360.

## Elevation & Depth

Flat by default. Surfaces separate by tone (paper vs white) and a 1px Ledger Rule border. Shadows exist only on floating layers.

### Shadow Vocabulary
- **Chart tooltip** (`0 4px 16px rgb(0 0 0 / .14)`): hover tooltips inside charts.

### Named Rules
**The Flat-At-Rest Rule.** Nothing carries a shadow until it floats above the page.

## Shapes

Small, consistent radii: 6px on buttons and inputs, 10px on cards, 999px on badges and chips. Borders are 1px; interactive boundaries use Control Edge so they stay visible.

## Components

### Buttons
- **Shape:** gently squared (6px), 32px tall (28px small).
- **Primary:** Ledger Teal fill, white semibold text, one per view at most.
- **Outline (default):** white with a Control Edge border; hover tints to the muted ground.
- **Ghost / Link:** teal text, hover tint only.
- **Press / Focus:** scale .97 on press (120ms); 2px teal focus outline with 2px offset.

### Chips / Badges
- Pill-shaped, 12px text. `warn` is amber on pale amber, `critical` red on pale red, `info`/`ok` are neutral. A verdict chip uses Undervalued Blue or Overvalued Orange on its pale tint.

### Cards / Containers
- **Corner Style:** 10px. **Background:** Card White. **Border:** 1px Ledger Rule. **Padding:** 14px 16px. No shadow.

### Inputs / Fields
- White fill, Control Edge border, 6px radius, 2px teal focus outline.

### Navigation
- Rail links (real routes, `/c/:ticker/:view`); the active view is a filled primary block. On narrow screens the rail scrolls sideways as a row.

### Charts (signature)
ECharts with tokens read from CSS at runtime, so charts follow the theme. Value axes carry round-number ticks and a faint grid; value marks are coloured by meaning (blue/orange/neutral between ±15%); tooltips stay inside the chart. Updates tween in merge mode; no entrance animation. Most charts have an Expand dialog, and the football field has a table alternative.

## Do's and Don'ts

### Do:
- **Do** use blue and orange only to mean undervalued and overvalued.
- **Do** put numbers in `tabular-nums` and use a true minus (−).
- **Do** keep text pairs at 4.5:1 and control boundaries at 3:1, in both themes.
- **Do** show ranges, caveats and "not meaningful" states instead of one confident number.
- **Do** read chart colours from the tokens so dark mode works.

### Don't:
- **Don't** use red for an overvalued stock; red means error.
- **Don't** add resting shadows, gradients or decoration to cards.
- **Don't** animate layout properties; use opacity and transform, and honour reduced motion.
- **Don't** introduce a second typeface or an accent colour beyond teal.
