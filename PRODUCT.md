# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Self-directed retail investors who check whether a US large or mid cap is priced below or above what its fundamentals support (a margin of safety). Today the owner uses it alone, self-hosted; the intended audience is eventually the public, so the interface must stand on its own for people who did not build it. Primary use is at a desk, with phone use as a secondary need.

## Product Purpose
Mosa ("margin of safety") is an Alpha Spread-style valuation tool. For a ticker it builds a discounted-cash-flow valuation (residual income for banks, brokers and fintechs) from free public data, compares it to relative multiples against peers, and shows what the current price implies. Success is a user who understands what the price is pricing in and how far that sits from a reasoned value, not one who is handed a target.

## Positioning
Every default assumption is derived by a documented rule from the company's own filings and market data, and each is shown with its provenance and can be overridden. Rules are validated against a frozen 222-ticker universe for sector-level bias rather than tuned to individual prices. Free data only: SEC EDGAR, Yahoo Finance, FRED, Damodaran.

## Operating Context
Self-hosted FastAPI backend and a React/TypeScript single-page app (Vite, Tailwind v4, shadcn/ui, ECharts), listening on 0.0.0.0. Users browse by ticker (`/c/:ticker/:tab`, default tab Summary), adjust assumptions with sliders, and read a verdict, DCF, sensitivity, Monte Carlo and Relative (peer multiples) tabs. Insurers and foreign filers are unsupported and say why.

## Capabilities and Constraints
- Verdict uses ±20% margin-of-safety thresholds; low-reliability results carry a caveat and unusable results read "Not meaningful".
- Valuations are ranges and scenarios (bear/base/bull, Monte Carlo), never a single certain number.
- Defaults are rule-based from history, not forecasts; the UI must make that clear.
- Undecided: hosting, persistence and licensing for a public release (ADR 012, issues #14 and #3).

## Brand Commitments
Name: Mosa. No logo, voice or identity commitments beyond the name have been set.

## Evidence on Hand
Validation reports in `docs/validation/`, model documentation in `docs/models/`, architecture notes in `docs/architecture/frontend.md`. No testimonials, customers or usage data exist; do not invent any.

## Product Principles
1. Never imply certainty: show ranges, reliability and "not meaningful" states instead of one confident number.
2. No advice: report what the price implies against a reasoned value; never tell the user to buy or sell.
3. Every number is explainable: each assumption shows its source rule and can be overridden.
4. Say what the model cannot do: unsupported companies and weak data are stated plainly, not hidden.
5. Scanability first: this is a tool people work in; verdict first, detail on demand.

## Accessibility & Inclusion
WCAG AA, including contrast and keyboard operation; respect reduced motion; layouts must work at phone width. Desktop-first.
