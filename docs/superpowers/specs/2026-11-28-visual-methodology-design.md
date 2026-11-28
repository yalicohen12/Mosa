# Visual Methodology page

Status: draft, awaiting approval. Branch from `dev`, after the investments fix (both edit this page).

## Why
The page is eight sections of prose and formula blocks. A reader should understand how the value is built by
looking at it.

## Goals
Each model step has a picture, and one made-up company runs through all of them. Non-goals: sliders, real
ticker data, new models or numbers. Anti-goals: a second copy of the valuation engine in the browser;
decoration that carries no meaning; losing any current statement.

## Approaches
1. **Diagrams with one worked example (picked).** Simple, offline, little to play with.
2. Interactive sliders. Needs a second copy of the maths, which can drift.
3. The reader's chosen ticker. Accurate, needs picker and loading states, messier to learn from.

## Design
- Numbered steps: forecast, discount, terminal value, bridge to value per share, margin of safety. Then
  reverse DCF, Monte Carlo, relative, banks, data and limitations.
- Pictures (HTML/CSS or inline SVG, no chart library): yearly cash-flow bars plus terminal block; a $100
  future payment shrinking at the discount rate; WACC split bar; bridge waterfall; price against the
  undervalued / fair / overvalued bands; reverse DCF as value-equals-price; a value histogram with the price
  line; a relative range bar; book value plus excess returns.
- The example is labelled "made-up company". Its numbers are constants that add up exactly (the builder picks
  them; a test checks the bridge and per-share arithmetic).
- Each step shows picture, one or two sentences and the formula; the rest of today's text sits under a
  "Details" disclosure.
- Kept: section ids in `methodAnchors.ts`, formulas as real text, thresholds from `verdictConfig`, the
  disclaimer, the Limitations text visible.
- `DESIGN.md` rules apply: blue and orange only for under/overvalued, tabular figures, both themes, 4.5:1
  text, phone width, reduced motion. Every picture has a text alternative.

## Left to the builder
Component split, picture layout, example figures. Use the `impeccable` skill for the visual work.

## Tests
Existing `methodology-links.test.tsx` and `disclaimer.test.tsx` pass; add the arithmetic check and one that
each picture has an accessible name.
