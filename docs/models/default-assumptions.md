# Default assumptions: the rulebook

What Mosa pre-fills for **revenue growth** and **EBIT margin**, per type of company, and which numbers are judgement. Source of truth is `app/engine/defaults.py`; this page is for review and argument. Nothing here is calibrated against outcomes (see backtest idea in [ideas](../roadmap/ideas.md)).

Defaults are a starting point: every number is editable in the UI, and each shows its provenance on hover.

## 1. How a forecast is built from the two inputs
- **Revenue growth:** year-1 growth `g1`, then a straight-line fade to the terminal growth rate (min(rf - 0.25%, 3%), 2% for a shrinking business; see 6g) by year 10. A custom per-year path can replace it.
- **EBIT margin:** starts at today's (TTM) margin and moves in a straight line to the **target margin** over `converge` years (5 normally).
- So the rules below only choose `g1`, the target margin, and `converge`.

## 2. Revenue growth `g1`

| Company type | Rule | Bounds |
|---|---|---|
| **Normal** (≥6 fiscal years of history) | 60% × 5-year revenue CAGR + 40% × latest year-on-year growth | clamp to **-10% … +30%** |
| **Normal, rebound** | if latest yoy is more than **3×** the CAGR (and 5%), ignore yoy, use CAGR only (a trough rebound, not a trend) | same |
| **Shorter history** (3-5 years) | same, using a 3-year CAGR | same |
| **Very short history** | the single available measure (TTM yoy or CAGR), flagged | same |
| **No history** | 5% placeholder, flagged critical | same |
| **Cyclical** (see §5) | multi-year CAGR only, single-year growth ignored | clamp to **-10% … +15%** (placeholder) |

## 3. Target EBIT margin

| Company type | Rule | Bounds |
|---|---|---|
| **Normal** | median of the last ~5 fiscal-year margins and TTM, kept within **±5 points** of today's margin | clamp to **-10% … +60%** |
| **Cyclical, today's margin within 10 pts of its all-years median** | median of all fiscal years (up to 6) | same |
| **Commodity producer** (SIC 1000-1499, 2900-2999) | same rules, but the "median" is over the **latest 3 fiscal years** only (the all-years median is dominated by the 2021-22 price boom) | same |
| **Cyclical, today's margin >10 pts from the median** | base = **midpoint** of the median and today's margin; margin falls to it in **3 years** if today's is the peak | |
| **Cyclical, profitable now, median below 10%** (loss-heavy history) | floored at 10%, flagged | |
| **Loss-making** (target below **2%**) | **10% placeholder**, reached over **10 years**, flagged PLACEHOLDER | |

Margins are lease-adjusted (lease interest added back to EBIT).

## 4. Bear / Base / Bull

| | Growth `g1` | Margin | Also |
|---|---|---|---|
| Bear | base - 3 pts | base - 2 pts | exit multiple ×0.8 |
| Base | default | default | |
| Bull | base + 3 pts | base + 2 pts | exit multiple ×1.2 |

For a cyclical with today's margin >10 pts from its median, margins are not ±2: **bear = the through-cycle median, bull = today's margin minus 5 pts** (peak case; in a trough case bull = the median).
Scenarios change operating assumptions only: WACC and terminal growth are identical in all three (the discount rate is market-determined; DEFAULTS_VERSION 2, 2026-11-28).
Blended value = 25% bear + 50% base + 25% bull.

## 5. Which companies count as cyclical
By SIC code (`CYCLICAL_SIC`): oil/gas and mining (10xx-14xx), chemicals ex pharma (28xx), petroleum refining (29xx), primary metals (33xx), semiconductor equipment (355x), computer storage (3572), semiconductors (367x), autos (371x), water transport (44xx). Everything else uses the normal rules.
Known side effects: NVDA and AVGO are semiconductors, so they get the cyclical cap and margins; energy producers (XOM, CVX, COP) are flagged but their margins are not yet mean-reverted well.

## 6. What the rules produce (growth `g1` / target margin, base case)

| Type | Ticker | g1 | Margin | Comment |
|---|---|---|---|---|
| Steady | KO | 7% | 26% | rules work well |
| Steady | PG | 3% | 22% | |
| Steady | JNJ | 5% | 22% | |
| Mega-cap tech | AAPL | 9% | 32% | low vs what the market prices |
| Mega-cap tech | MSFT | 16% | 47% | |
| Mega-cap tech | META | 22% | 38% | |
| High growth | PLTR | 30% | 41% | at the growth cap |
| High growth | SNOW | 30% | 10% | growth cap; margin from loss placeholder |
| Low margin, steady | WMT | 5% | 4.5% | keeps own margin |
| Low margin, steady | COST | 9% | 3.8% | |
| Cyclical | MU | 15% | 49% (bear 24 / bull 70) | cyclical cap and midpoint |
| Cyclical | NVDA | 15% | 56% | probably too harsh on growth |
| Energy | XOM | 13% | 13% | CAGR on commodity swings |
| Loss-maker | RIVN | 15% | 10% | placeholder |

## 6b. Regulated utilities (SIC 4900-4999): capex fades to D&A x (1+g)
Utilities spend 1.5-2.5x D&A on rate-base build-out (DUK capex 44% of revenue vs D&A 24%), so FCFF is negative today. Holding that capex forever (the engine's terminal year only floors capex at D&A) gives a negative value (DUK -$32 vs $131). Rule: `capex_pct_rev_start = max(3y mean capex, D&A)` (also floors tag-gap capex, e.g. AEP), `capex_pct_rev_end = D&A x (1 + terminal growth)`; the engine interpolates linearly over the horizon. Other sectors are unchanged. Known limit: NEE stays near half of price because its working-capital default is clamped at +40% of revenue change, a separate issue.

## 6c. Damodaran industry inputs (beta fallback, exit multiple)
Company -> Damodaran industry via `app/data/industry_map.py` (Yahoo industry, else SIC range, else none; see [sources](../data/sources.md)). With a match:
- **Exit multiple** = industry EV/EBITDA (positive-earnings firms, median), clamped to **6-25x**; 12x when unmatched or the industry has no EV/EBITDA. It only drives the **exit-multiple terminal method** (and the scenario/Monte Carlo legs that use it). The default terminal method is Gordon, so **the headline base/blended value does not change**. Many industry medians sit above the cap (semis 34.8x, software/internet 30x, autos 47.8x -> 25x) and a few below (E&P 5.1x -> 6x).
- **Beta** (since DEFAULTS_VERSION 2) = 2/3 x own Blume-adjusted regression + 1/3 x industry beta (`BETA_REGRESSION_WEIGHT`); with no regression the industry beta alone. Industry beta: Damodaran unlevered beta x (1 + (1 - tax) x D/E), with the same market D/E (debt + leases over market cap, debt weight capped 60%) and tax rate used elsewhere. Simplification: no cash adjustment, current rather than target D/E.
- A data-quality **info** note states the industry used and any clamp. Financials (residual income) keep their own inputs.

## 6d. Durable-compounder rules (PLACEHOLDER, general to all sectors)
Found by the tech-bias diagnosis ([decomposition](../validation/tech-bias-decomposition.md)): the biggest gap vs price is a high CAPM discount rate (tech WACC 10.8% vs 6.4% implied) plus a growth fade that gives no credit for durable excess returns.
- **Terminal beta reversion** (`TERMINAL_BETA = 1.0`): in the stable-growth terminal stage a beta above 1.0 reverts to 1.0 (high beta is largely growth-stage and operating-leverage risk). Only the Gordon terminal value uses the lower rate (`Assumptions.terminal_wacc_delta` = -(beta-1) x ERP x (1-D/V), floored at -5 pts); the explicit period and the discounting of the terminal value use the full WACC. Since DEFAULTS_VERSION 2 the reversion is symmetric: a beta below 1.0 also moves to 1.0 in the terminal stage (delta positive, capped at +5 pts), see 6g.
- **Growth hold** (`GROWTH_HOLD_ROIC_MULT = 1.5`, `GROWTH_HOLD_YEARS = 3`): if the company is not cyclical, ROIC (TTM EBIT x (1-tax) over last-FY equity + debt + leases + NCI - cash) exceeds 1.5 x WACC and g1 > 5%, growth stays at g1 for 3 extra years before the linear fade (`Assumptions.growth_hold_years`). Firms with durable excess returns keep reinvesting at high returns for longer; negative or missing invested capital gives no hold. Known limit: buyback-shrunk equity inflates ROIC (AAPL).
Effect on the universe: tech median base/price 0.49 -> 0.55; no other sector moves out of its band.

## 7. Every judgement number in one place (change these if you disagree)

| Number | Where | Meaning |
|---|---|---|
| 60% / 40% | growth blend | weight on 5-year CAGR vs latest year |
| -10% / +30% | growth clamp | normal companies |
| 3× | rebound guard | latest yoy vs CAGR |
| 15% | `CYCLICAL_GROWTH_CAP` | placeholder |
| ±5 pts | margin window | around today's margin |
| -10% / +60% | margin clamp | |
| 10 pts | cyclical trigger | today's vs through-cycle |
| midpoint (50/50) | cyclical base margin | assumption |
| 3 years | `CYCLICAL_PEAK_CONVERGE` | placeholder; 5 otherwise |
| 2% | `BREAKEVEN` | below this = loss-maker |
| 10% over 10 yrs | `LOSS_MAKER_TARGET` | placeholder |
| ±3 pts growth, ±2 pts margin | scenarios | |
| 25/50/25 | blend weights | |
| D&A x (1+g) | utility terminal capex (`is_utility`) | rate base grows with g |
| 6-25x | exit multiple clamp | applied to Damodaran industry EV/EBITDA |
| 1.0 | `TERMINAL_BETA` | placeholder: terminal-stage beta cap |
| 1.5 x WACC / 3 years | `GROWTH_HOLD_ROIC_MULT` / `GROWTH_HOLD_YEARS` | placeholder: ROIC gate and extra years of year-1 growth |
| 5 years, 6 FY | history windows | shorter than a full memory cycle |

## 8. Questions for review
1. Should growth caps differ by company size or by industry growth rate instead of one 30%?
2. Is the 60/40 blend of long and short growth right? Should high-growth companies fade from a higher start?
3. Should cyclical growth really be capped at 15% (hurts NVDA)? Exempt high-growth semis?
4. Should the cyclical base margin be the midpoint, or weighted toward the through-cycle (about 1/3 current, 2/3 median)?
5. Energy: apply the same through-cycle treatment?
6. Is a 10% loss-maker placeholder reasonable? Per-industry targets (e.g. software 20%, autos 6%)?
7. Replace all of this with analyst-style per-company overrides, or a backtested rule?


## Reliability signal

`GET /api/companies/{t}` returns `reliability: {"level": "ok" | "low" | "unusable", "reasons": [...]}` for every `status: "ready"` payload. It is derived from `data_quality` and the scenario values; the numbers are never floored or hidden.

- `low`: any `critical` data_quality item (a missing core input such as total_debt, capex or ebit; RI sanity checks: tangible equity <= 0, book value per share < 1% of price, |net income / equity| > 100%); or base <= 0 for a loss-making company; or bear/base/bull not ordered.
- `unusable`: a bear/base/bull value is not finite, or base <= 0 for a profitable company ("not meaningful": check the inputs and whether the model fits the business).
- `ok`: none of the above.

## Unsupported by design

`status: "unsupported"` (HTTP 200, with `reason`) is returned for: REITs (SIC 6798), insurers (SIC 63xx, residual income is out of scope), foreign private issuers with no us-gaap facts (IFRS filers), and filers with no usable US-GAAP revenue / share count / common equity. Unknown or delisted tickers stay a 404 (`ticker_not_found`). Asset managers (SIC 628x) are valued with the FCFF model; broker/dealers (6211, incl. BLK) stay on residual income, and a non-positive tangible equity falls back to total book with a critical flag.

## 6e. Capex fade for growth capex, and share-count cross-check (2026-11-20)

- **Capex:** when 3y mean capex exceeds D&A by more than 15% and growth is above terminal, the terminal capex ratio is `D&A + (capex - D&A) x (terminal g / year-1 g)`. Net investment scales with growth, so it cannot stay at the AI/build-out level for 10 years plus the terminal year (ORCL held 40% of revenue in perpetuity: $7 vs a $103 price; now $147). Utilities keep their own D&A x (1+g) rule. Universe effect: |log(base/price)| > ln 3 outliers 38 -> 34, median 0.90 -> 0.94, tech 0.55 -> 0.60, profitable-but-negative 5 -> 3 (report: docs/validation/universe-2026-11-20-capex.md).
- **Shares:** if the SEC share count differs from Yahoo market cap / price by more than 1.5x either way, the implied count is used and a warning added (Visa's XBRL has one share class only: $1,651 -> $396 vs a $407 price).

## 6f. ROIC-linked terminal value (supersedes the growth-hold rule of 6d) (2026-11-20)

Modelled on Damodaran's published NVDA sheet (terminal reinvestment rate = g / ROIC; stable growth <= risk-free).
- `terminal_roic` = current ROIC clamped to [WACC, WACC + 3 pts]; terminal FCFF = NOPAT x (1 - g / ROIC). Replaces "capex >= D&A, NWC" in the terminal year when set (legacy path kept for `terminal_roic=None`).
- Terminal growth default = risk-free - 0.25% (was min(2.5%, ...)). Alone, the ROIC charge pushed the universe median to 0.78 and flagged staples/utilities biased low; together with higher g: median 0.98, only utilities (n=5) outside [0.6, 1.6]. Report: docs/validation/universe-2026-11-20-roic-g.md.
- Growth hold removed (it stacked with the beta reversion to take NVDA from $188 to $307). Terminal beta reversion kept.
- Not done: industry-margin blend for extreme margins; sales-to-capital reinvestment in the explicit period.

## 6g. Discount-rate model (DEFAULTS_VERSION 2, 2026-11-28; supersedes parts of 4, 6c, 6d, 6f)
Why: large mature companies (T, TMUS, DG, BMY, HCA) were valued 2-4x price because WACC was too low (regression betas 0.5-0.6) and terminal g (rf - 0.25% = 4.6%) left a WACC-minus-g gap of 1-2 pts, and the bear/bull cases moved WACC and g too (bull 3-10x bear).
- **Beta** = `BETA_REGRESSION_WEIGHT` (2/3) x Blume-adjusted regression + 1/3 x industry unlevered beta relevered at the company's market D/E and tax (Hamada). Regression missing: relevered industry beta. Neither: 1.0. The point-in-time path uses the Damodaran industry chosen by SIC only (Yahoo's industry is not point-in-time) and today's table.
- **Terminal beta** reverts to `TERMINAL_BETA` 1.0 from either side: `terminal_wacc_delta` = -(beta - 1) x ERP x (1 - D/V), clamped to +-5 pts.
- **Terminal growth** = min(rf - 0.25%, 3%) (`TERMINAL_GROWTH_CAP`), and min(that, 2%) when the 5y revenue CAGR is negative (`TERMINAL_GROWTH_SHRINKING`).
- **Scenarios** (section 4) no longer move WACC or terminal growth.
- **Terminal ROIC** = WACC + premium; premium = min(3 pts, half of (3y median ROIC - WACC)) from the ROIC tree (`app/engine/roic.py`), 0 when below WACC or with fewer than 3 years of ROIC.
- **D&A** = min(3y mean, TTM) of revenue (acquired-intangible amortisation rolling off must not carry forward).
- **Tax** = pooled: sum of taxes / sum of pretax income over the profitable fiscal years of the last three, clamped 10-35% as before.
- **Start margin**: for non-cyclicals, when the TTM EBIT margin is more than `MARGIN_DISTORTION` (8 pts) below the 3-fiscal-year median, one-off charges (acquired IPR&D, impairments, restructuring) are assumed and the median is used. SEC-tag-based exclusion of those items was not built (new normalizer tags + schema change; the median rule covers the same cases without a normalizer version bump). Only downward distortions are treated: a higher TTM margin is usually real growth (NVDA).
- Saved value histories carry `DEFAULTS_VERSION` and are recomputed when it changes.
