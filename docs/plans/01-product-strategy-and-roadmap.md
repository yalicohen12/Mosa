# 01 – Product strategy and roadmap

> **Tracking issue:** [#199](https://github.com/yalicohen12/Mosa/issues/199) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

Status: proposal, 2026-11-20. Owner: product. Inputs: `docs/goal/*`, `docs/specs/*`, `docs/roadmap/todo.md`, the unmerged `docs/roadmap/ideas.md` (branch `origin/docs/ideas`), and a read of `app/` and `web/src/`.
Method: vision analysis, product audit, pre-mortem (devil's advocate), then MVP/roadmap scoping. All four are folded into this one document. Nothing was written to `product-strategy/`.

## TL;DR
1. Mosa's engine is ahead of its product. The DCF, reverse DCF, Monte Carlo and relative engines are all there, but the UI gives **three different "values"** for one stock and never states a verdict. So "is it cheap?" has no single answer.
2. The riskiest assumption is not technical. It is **whether the history-based defaults deserve trust**. The AAPL fixture (`web/src/fixtures/company.json`, which may not match live output) puts base value at $147 against a $270 price. If live defaults call every quality compounder overvalued, users stop listening. A calibration backtest goes in **Now**, not later.
3. Mosa is stateless today. Nothing survives a reload: assumptions sit in zustand memory, and the only thing stored is a list of recent tickers in localStorage. The "revisit after earnings" job is impossible. Snapshots plus "why did it move" are the core of **Next**, behind a cheap first step: assumptions encoded in the URL.
4. North star: **Theses kept current**, meaning saved valuations re-checked within 30 days of a new 10-K/10-Q for that ticker. Guardrails: cold time to first value under 60 s, and the calibration bias of the defaults.
5. Cut or freeze: portfolio view, alerts, collaboration, REIT, insurers, segment XBRL and paid data. The screener is gated behind a bulk-universe ingest that also feeds base rates and the backtest.

---

## Contents
1. [Vision, sharpened](#1-vision-sharpened)
2. [Personas and jobs to be done](#2-personas-and-jobs-to-be-done)
3. [Product audit](#3-product-audit)
4. [Pre-mortem: why Mosa fails](#4-pre-mortem-why-mosa-fails)
5. [Core user journeys and where they break](#5-core-user-journeys-and-where-they-break)
6. [North-star metric and guardrails](#6-north-star-metric-and-guardrails)
7. [Roadmap: Now / Next / Later](#7-roadmap-now--next--later)
8. [Dependency graph](#8-dependency-graph)
9. [Cut list](#9-cut-list)
10. [Concrete designs for the Now items](#10-concrete-designs-for-the-now-items)
11. [Open questions that change the plan](#11-open-questions-that-change-the-plan)

---

## 1. Vision, sharpened

### Stated vision (docs/goal/vision.md, README)
"Know what a stock is worth, and how wrong you can be before you lose money." Intrinsic value from scenario DCF + relative + blend, live assumptions, Monte Carlo as the differentiator vs Alpha Spread.

### Revealed vision (what the code optimises for)
The code is built for **model depth**: a copula Monte Carlo, a vectorised DCF, a reverse solver for four variables, and seven multiples against peers and against the company's own point-in-time history. It is not built for **a decision**:
- No surface says "Undervalued / Fair / Overvalued, and how sure". The header (`web/src/components/Results.tsx:129-156`) shows the live DCF value, upside and margin of safety. The "Blended" chip next to it is a different number: the 25/50/25 scenario blend of the *default* assumptions (`app/api/routes.py:63-64`).
- The default landing tab is the DCF assumption panel (`web/src/pages/Pages.tsx:62`, `useState<Tab>('dcf')`), with about 20 sliders. Overview contains only the price-vs-value chart (`Pages.tsx:93-97`), even though `docs/architecture/frontend.md` promises a football field there.
- Nothing persists, so the product can only answer questions in the moment, never over time.

### Sharpened vision (proposal)
> **Mosa turns a stock price into an explicit bet.** In under a minute it shows what you have to believe to pay today's price, how plausible that is against the company's own history, and how much room you have to be wrong. When new numbers arrive, it tells you whether the bet still holds.

Three pillars, in order of priority:
1. **The market-implied bet** (reverse DCF stated in words and checked against history and base rates). This is the expectations-investing view, and Alpha Spread does not lead with it.
2. **Room to be wrong** (Monte Carlo percentile of price, breakevens, tornado). This is the stated differentiator, and it already exists.
3. **Staying right over time** (snapshots, attribution, new-filing detection). Today this is a total gap.

"Right to exist": everything runs on free, transparent data and an open model, self-hosted and with no paywall on the math. The real moat for a personal tool is that **the owner trusts it more than a website**. That trust has to be earned through calibration and transparency ([§4](#4-pre-mortem-why-mosa-fails)), not through more charts.

### Evidence status
| Question | Status | Evidence / note |
|---|---|---|
| Problem | Established | Margin-of-safety valuation of US large/mid caps (vision.md). The deprecated `SOFI-analysis.md` and `company-analysis-template*.md` reports (scope.md "Deprecated") show the owners did this by hand before. |
| Customer | Implied | "Personal use, no auth" (vision.md principles), so the customer is the two repo collaborators. ideas.md raises "if a second user is added", so this is not settled. |
| Pain acuity | Implied, vitamin-plus | A spreadsheet DCF exists as the status quo. Mosa saves time and adds MC, but nobody is forced to use it. |
| Success criteria | **Unknown** | No metric anywhere in docs/. This plan proposes one ([§6](#6-north-star-metric-and-guardrails)). |

### Load-bearing assumptions
| Assumption | Status | If wrong |
|---|---|---|
| History-based defaults give a sane starting value for large caps | **Untested**. The fixture shows AAPL base $147 vs $270 price; RIVN/SNAP needed a placeholder rule (todo.md phase 2) | Users anchor on a number they don't believe and stop using defaults, so the "60 s first value" journey dies |
| Free EDGAR XBRL is accurate enough without hand fixes | Partly unsupported: D&A partial for MSFT/AVGO/ORCL/AMD, XOM stale CIK, AAPL securities needed a normalizer bump | Every new ticker is a coin flip, and trust erodes |
| Users want distributions, not a point estimate | Untested | MC stays a curiosity tab |
| Single user forever | Unknown (ideas.md "Decide single-user vs shared before (P) items") | Persistence designed without a user key needs a later migration |
| Owners value financials coverage (SOFI) | Implied by the SOFI report heritage | If true, phase 5 is a top priority, not backlog |

---

## 2. Personas and jobs to be done

### P1 – The owner-analyst (primary, real)
Self-directed long-term investor, the repo collaborators. Holds about 10–30 US names, writes their own theses, and is comfortable with WACC and terminal value. Today: a spreadsheet DCF plus Alpha Spread/Yahoo plus markdown notes (the deprecated report templates).
- **JTBD-1 (decide):** *When I consider buying or adding to a position, I want to see what today's price assumes and how far wrong I can be, so I only buy with a margin of safety I understand.*
- **JTBD-2 (review):** *When a company reports, I want to know whether my thesis still holds and why my value changed, so I hold, add or sell for a reason rather than on price noise.*
- **JTBD-3 (record):** *When I've formed a view, I want it saved with my reasoning, so that future-me can grade it honestly.*

### P2 – The tip-checker (secondary, same human in a hurry, or a friend if a second user is admitted)
Hears a ticker, has five minutes, and will not touch sliders.
- **JTBD-4 (sanity check):** *When someone pitches me a stock, I want a one-screen verdict with its uncertainty, so I can dismiss it or dig in.*

### P3 – The calibrator (the owner wearing a skeptic's hat)
- **JTBD-5 (trust):** *Before I rely on Mosa's defaults, I want to see how they would have done historically, so I know when to override them.*

### Anti-personas (explicitly not served)
Traders (real-time quotes, alerts), quant screeners of the whole market, analysts needing consensus estimates, foreign/ADR/small-cap pickers (scope.md out of scope).

---

## 3. Product audit

### 3.1 Inventory
| Area | Item | Verdict | Note |
|---|---|---|---|
| Engine | FCFF scenario DCF, mid-year, leases as debt, Gordon/exit (`app/engine/dcf.py`) | **Creates** | Core. Golden tests exist (`tests/engine/test_dcf_golden.py`) |
| Engine | Reverse DCF, 4 variables (`app/engine/reverse.py`) | **Creates, under-exploited** | Shown as a small table under the forecast (`Results.tsx:241-264`). It should be the headline |
| Engine | Sensitivity WACC × g (`app/engine/sensitivity.py`) | Creates | The axis is wrong when the exit multiple is used (known) |
| Engine | Monte Carlo: copula, 10k draws, tornado, breakevens (`app/engine/montecarlo.py`) | **Creates (differentiator)** | Buried in tab 3. The editor exposes Dist/Centre/SD/Min/Max per variable, which is expert-only UX |
| Engine | Relative: 7 multiples, peers, own history, football field (`app/engine/relative.py`) | Creates | The blend ignores the user's live DCF (see 3.4) |
| Engine | Defaults + provenance (`app/engine/defaults.py`) | **Protects (critical)** | Provenance strings are good. They are shown only as an `i` tooltip (`SliderField.tsx:39`) |
| Data | EDGAR normalizer, Q4 derivation, TTM, quality flags | Creates | Not in git (known) |
| Data | Peers: yfinance industry/sector, size-ranked | Neutral | Loose (AAPL→MU/AMD/PLTR). Editable, but the first impression is weak |
| API | 9 endpoints | Creates | `/refresh` is documented but missing (known) |
| UI | Search + recent tickers (localStorage) | Neutral | No example tickers, no "what is Mosa" on the empty state |
| UI | Header: price, scenario chips, DCF tile | Creates / confusing | "Blended" here ≠ "Blended value" in Relative |
| UI | Overview tab | **Doesn't belong in current form** | Duplicates the chart already on the DCF tab |
| UI | DCF tab: ~20 sliders, growth path, forecast table, bridge, heatmap | Creates | The right tool for P1, the wrong first screen for P2 |
| UI | Financials tab (disabled, `Pages.tsx:91`) | **Doesn't belong** | A dead button. It also collides in name with the "Financials" *sector* (phase 5) |
| UI | Data-quality banner (`Pages.tsx:81-86`) | Protects | Good, but collapsed by default and not linked to the field it affects |
| Infra | `dev.sh`, prod static serving | Neutral | SPA deep links 404 in prod (known) |

### 3.2 What's missing (relative to the sharpened vision)
| Gap | Why the vision needs it | Cost of absence |
|---|---|---|
| A single verdict with a range | JTBD-4, "is it cheap?" | The user has to reconcile 3 numbers in their head |
| Market-implied story in words | Pillar 1 | The reverse-DCF table is read by nobody |
| Persistence (any kind) | JTBD-2/3, pillar 3 | No reason to return, and no way to grade past views |
| Data freshness (latest filing, period end) | JTBD-2 | The user cannot tell if Q3 numbers are in. `history` labels TTM with no period end (`routes.py:70`) |
| Calibration of defaults | JTBD-5, top risk | Trust is unearned |
| Shareable / restorable state | JTBD-3, P2 | Can't send a valuation, and a reload loses all edits |
| Base rates ("outside view") | Pillar 1 | Growth assumptions are never checked against how often companies achieve them |
| Instrumentation | §6 | No way to know whether the 60 s goal is met |

### 3.3 Debt ledger
**Technical** (most is owned by the system plan, and only the product impact is listed here)
| Item | Interest | Pay now? |
|---|---|---|
| Data layer missing from git | Nobody else can run the app, and Python CI is impossible | Yes, P0 (core issue "Commit the missing data layer") |
| Unbounded in-process caches, 1 h TTL (`routes._ctx`, `relative._cache`) | Fine for one user. Blocks snapshots that must pin a data version | Fold into persistence work |
| No data version exposed in `/companies` payload | Snapshots can't say "valued on 10-Q filed X" | Yes, with N6 |

**Product**
| Item | Interest | Pay now? |
|---|---|---|
| Three "values" (header DCF, header "Blended", Relative "Blended value") | Erodes the core promise | **Yes, P1** |
| Relative blend uses *default* scenario DCF, not the user's assumptions (`app/api/relative.py:61-62`) | The user tunes the DCF, opens Relative, and sees a blend that ignores the change | **Yes, P1** |
| scope.md says no alerts/portfolio, ideas.md proposes them | Roadmap drift | Resolve here: cut ([§9](#9-cut-list)) |
| todo.md and ideas.md both act as trackers | Conflicts with the move to GitHub issues (README) | Mark todo.md historical once issues exist |

**UX**
| Item | Interest | Pay now? |
|---|---|---|
| First screen is 20 sliders | P2 bounces | Yes (verdict-first Overview) |
| Disabled Financials tab | Looks unfinished | Yes, S (replace with Statements) |
| MC editor is expert-only | MC, the differentiator, goes unused | Next ("simple mode": one width slider) |
| Provenance hidden in tooltips | Defaults look arbitrary | Now, inside the verdict "Why this value" |
| Relative first load ~10 s with only a spinner | Feels broken | Now, prefetch after company load |

### 3.4 Verified product bug behind the "three values" problem
- `app/api/relative.py:61-62` builds `dcf = {"low": sv["bear"], "mid": sv["base"], "high": sv["bull"]}` from `ctx.payload["scenario_values"]`, which come from **default** assumptions (`routes.py:63`). `GET /relative` takes no assumptions, only `dcf_weight` (`web/src/api/client.ts:96`).
- Scenario: on `/c/AAPL`, raise target EBIT margin so that "DCF value" reads $220. Open Relative. "Blended value" still mixes $147 base, and the football field "DCF (bear-bull)" bar is unchanged.
- `Results.tsx:146` labels the 25/50/25 scenario blend "Blended", and `Relative.tsx:50` labels DCF×relative "Blended value". Same word, different maths.

### 3.5 Prioritised improvements (impact ÷ effort)
1. One canonical value plus a verdict-first Overview: high impact, M.
2. Market-implied story card: high impact, S, reuses `reverse`.
3. Assumptions in the URL: high, S, zero backend.
4. Calibration backtest of defaults: very high (trust), M.
5. Data-freshness strip plus a real `/refresh`: medium-high, S.
6. Snapshots plus attribution: very high (retention), M, needs a decision on users.

---

## 4. Pre-mortem: why Mosa fails

**Verdict.** In a year Mosa is abandoned, not because the maths is wrong but because the owners stopped believing its numbers and had no reason to come back. The defaults said AAPL, MSFT and NVDA were 30–50% overvalued every time, so the owners overrode every slider until the tool only echoed their priors. A data glitch (partial D&A, a stale CIK) burned them once on a real decision. Meanwhile Alpha Spread and a spreadsheet already covered "a number for a ticker", and Mosa never built the one thing they lack: memory of what you believed and why it changed.

### Attacks
**Users won't adopt it (even the owners)**
- *Defaults are structurally bearish on quality compounders.* A 10-year fade to about 2.5% terminal growth, a WACC near 9% and a margin target from 5-year averages will undervalue any company whose returns on capital persist. **Severity: Fatal.** Fix: calibration backtest (N8), outside-view base rates (X3), and a "price implies" story that reframes the question from "what's it worth" to "what must you believe".
- *A spreadsheet is good enough.* **Serious.** Fix: win on what spreadsheets can't do cheaply: MC, auto-updating fundamentals, attribution across filings, XLSX export so the spreadsheet is a complement rather than a competitor.
- *No reason to return.* **Fatal for a tool, survivable for a calculator.** Fix: snapshots, new-filing detection, watchlist (Next).

**Engineering will struggle**
- *Free XBRL is a long tail of per-company quirks.* Each fix bumps `NORMALIZER_VERSION`. **Serious.** Fix: make data quality first-class (a per-ticker trust score from existing flags, a cash-flow cross-check), and say "not supported" rather than show a wrong number.
- *Two-person bus factor, with the data layer living on one laptop* (known). **Serious, cheap to fix**: commit it now.
- *Scope creep into financials, REITs and insurers.* Each is an L-sized model. **Serious.** Fix: only phase 5 (banks/fintech) survives, gated by open question Q2.

**Competitors could win**
- *Alpha Spread, Simply Wall St, GuruFocus and Finbox already show DCF, multiples and a verdict, with broad coverage and polish.* For a self-hosted personal tool this is **Survivable**: Mosa doesn't need to win a market, only the owners' trust. It is **Fatal** if the ambition quietly becomes "a product others use" without a decision.
- *Generic LLM chat can now produce a DCF on request.* **Survivable**: no reproducibility, no data provenance, no MC. Mosa's answer is determinism plus provenance.

**Unrealistic assumptions**
- "Monte Carlo is our differentiator." This is a claim, not evidence. The MC distribution "reflects the user's chosen uncertainty" (monte-carlo.md caveat). Without calibrated default widths it is spread around a biased centre. What would prove it: the backtest shows that price percentile in the default MC distribution has predictive value for the 3-year return.
- "A screener is the next big thing." A screener on biased defaults ranks every quality compounder last. It is gated behind calibration.
- "First load takes a few seconds" (`Pages.tsx:51`). Unmeasured. EDGAR companyfacts plus 5 years of yfinance plus beta plus FRED on a cold cache, followed by about 10 s for Relative, can easily exceed 60 s end to end.

### The three that could actually kill this, and the de-risking
1. **Untrustworthy defaults.** Fix: N8 calibration backtest now. Kill/pivot rule: if median base-value / price across the coverage set is below 0.7 or above 1.4 at most historical dates, the defaults get reworked before any new surface is built on them.
2. **No memory, so no return.** Fix: N5 URL state now, then N11/X1 snapshots plus attribution. Success signal: the owners keep at least 10 live theses after 2 months.
3. **Silent wrong data.** Fix: N6 freshness strip, a trust score in the verdict, and the D&A and XOM fixes (core issues). Rule: any `critical` flag must block the verdict line ("not enough reliable data") instead of being a collapsed banner.

---

## 5. Core user journeys and where they break

### J1 – First valuation in under 60 s (P2, JTBD-4)
| Step | Today | Break |
|---|---|---|
| 1. Open `/` | Search box, recent chips | No example tickers on first run, and no explanation of what Mosa does |
| 2. Type AAPL, Enter | `nav(/c/AAPL)` | OK |
| 3. Cold load | Spinner "first load can take a few seconds" (`Pages.tsx:51`) | **Unmeasured.** No progress stages (filings → prices → beta) |
| 4. Land on page | **DCF tab** with ~20 sliders (`Pages.tsx:62`) | The verdict is not on screen. The header tile shows "DCF value / Upside / Margin of safety" with no range and no confidence |
| 5. Understand the number | Provenance in `i` tooltips. Data-quality banner collapsed | The user can't see why $147, or whether to trust it |
**Fix:** N3 verdict Overview as the default tab, N7 cold-start stages plus instrumentation, N4 market-implied story, and an empty state with 5 example tickers.

### J2 – "Is it cheap?" (P1/P2)
| Step | Today | Break |
|---|---|---|
| Compare value vs price | Header: live DCF vs price | Point estimate only |
| Cross-check multiples | Relative tab, ~10 s first load | Its "Blended value" ignores the user's DCF (relative.py:61) |
| Synthesise | User reconciles header DCF, the header "Blended" chip, and the Relative "Blended value" | **No single answer** |
**Fix:** N2 canonical value: one definition (`value_low/mid/high` = blend of the live DCF scenario range and the relative range), used in the header, the chart and the football field. N3 verdict sentence (illustrative numbers): "At $270, AAPL trades **above** Mosa's range ($128–$196). The price implies 9.8 % revenue CAGR for 10 years; AAPL grew 4.1 % over the last 3."

### J3 – "How wrong can I be?" (P1, pillar 2)
| Step | Today | Break |
|---|---|---|
| Open MC | Tab 3. Auto-runs on first open (`MonteCarlo.tsx` effect) | Good |
| Read result | P(value > price), price percentile, percentile table, tornado, breakevens | Good content, but 3 clicks deep and not reflected in the header or Overview |
| Adjust uncertainty | Per-variable Dist/Centre/SD/Min/Max + correlations | Expert-only. There is no "I'm less or more sure" control |
| Heatmap | WACC × terminal growth always | Wrong axis under exit multiple (known) |
**Fix:** surface P(value > price) and the price percentile in the verdict (N3, using a cached default MC run). Add "Uncertainty: narrow / normal / wide" as one control that scales all SDs (X5). Heatmap axis fix (core issue).

### J4 – Revisit after earnings (P1, JTBD-2, pillar 3)
| Step | Today | Break |
|---|---|---|
| Know there's new data | Nothing | **No filing date in the payload.** TTM has no period end |
| Recall what I believed | Nothing: zustand memory only (`store.ts`), lost on reload | **Total break** |
| See what changed and why | Nothing | **Total break** |
| Update the view | Manual re-entry of every slider | Friction |
**Fix:** N5 URL state (immediate), N6 freshness strip, N11 snapshots v0, X1 re-run plus attribution, X2 watchlist with a "new filing since snapshot" badge, X4 thesis checks.

---

## 6. North-star metric and guardrails

Mosa is self-hosted with no telemetry, so every metric must be computable **locally from Mosa's own store**. No external analytics.

**North star: Theses kept current (TKC)**
```
TKC = # saved theses (latest snapshot per ticker) where
      snapshot.created_at >= latest_filing.filed_at(ticker)
      OR now - latest_filing.filed_at < 30 days   # grace window
```
Why: it only moves when the product delivers all three pillars. A thesis exists (decide), it is saved (record), and it is refreshed after new data (review). It is countable from the snapshot table plus EDGAR filing dates already fetched. Target: 10 theses kept current by end of Next, 25 by end of Later.

**Guardrails**
| Metric | Definition | Target | Source |
|---|---|---|---|
| Cold time to first value (TTFV) | `/c/:t` navigation → verdict rendered, cold cache, p50 | < 60 s (stretch < 20 s) | `performance.mark` in the SPA, logged to `POST /api/telemetry/local` (SQLite, local only) |
| Warm TTFV | Same, warm cache | < 2 s | same |
| Default bias | median(base value / price) over backtest observations | 0.8–1.25 | N8 report |
| Default discrimination | Spearman ρ(value/price at t, 3y forward excess return vs SPY) | > 0 and stable | N8 report |
| Data trust | Share of tickers opened with no `critical` flag | > 90 % | quality flags |

Leading indicators: snapshots created per week, re-runs per snapshot, share of sessions that open the verdict without touching a slider.

---

## 7. Roadmap: Now / Next / Later

Horizons: **Now** about 0–6 weeks, **Next** about 6–16 weeks, **Later** from 4 months. IDs are referenced in the graph. Items from todo.md / ideas.md are tagged with their origin, and new ideas are tagged **NEW**.

### Now: "a trustworthy answer, fast" (retire risks 1 and 3, start 2)
| ID | Item | Origin | P | Effort |
|---|---|---|---|---|
| N1 | Commit the data layer plus CI (dependency, owned by the core/system plan) | known | P0 | S |
| N2 | **One canonical value**: relative blend uses the live DCF; rename the header "Blended" to "Scenario-weighted"; one `value_range` everywhere | NEW (bug) | P1 | M |
| N3 | **Verdict-first Overview** as the default tab: verdict sentence, range bar, P(value > price), football field, trust score | NEW (frontend.md promised the football field) | P1 | M |
| N4 | **Market-implied story**: reverse DCF in words vs 3y/5y history | ideas C "peer-implied" (generalised) + NEW | P1 | S |
| N5 | Assumptions in the URL (`?a=` compressed) for restore and share | ideas D "shareable URL" | P1 | S |
| N6 | **Data freshness strip** plus a real `POST /refresh`: latest form/filed/period end, price as-of, cache age | todo/api.md (`/refresh`) + NEW | P1 | S |
| N7 | Cold-start stages plus local TTFV instrumentation; prefetch `/relative` after company load | NEW | P2 | S |
| N8 | **Calibration backtest of defaults** (script plus report) | ideas C "Backtest" (promoted) | P0 | M |
| N9 | Replace the disabled Financials tab with **Statements** (5y history already in payload) | todo phase 2 frontend gaps + NEW | P2 | S |
| N10 | First-run empty state: 5 example tickers, a one-line explainer, `SEC_USER_AGENT` missing check | NEW | P3 | S |
| N11 | **Decide users and persistence** (ADR 012) and build snapshot storage v0 | ideas "Prerequisite" | P1 | M |
| — | Core fixes already filed: partial D&A, XOM CIK, Damodaran CSVs, heatmap axis | todo.md | P1–P2 | — |

Success signal for Now: the owners can open any of the 15 coverage tickers cold and read a verdict in < 60 s; the backtest report exists and either validates the defaults or produces a defaults change.

### Next: "remember and re-check" (retire risk 2)
| ID | Item | Origin | P | Effort |
|---|---|---|---|---|
| X1 | Snapshots UI plus **"why did it move" attribution** | ideas A (1) | P1 | M |
| X2 | **Watchlist** with MoS, price percentile, "new filing since snapshot" badge | ideas B (2) | P1 | M |
| X3 | **Outside-view base rates**: percentile of the assumed revenue CAGR / margin among similar-size US companies | NEW | P1 | M |
| X4 | Thesis checks: pin 1–3 assumptions as beliefs and compare to actuals on each filing | ideas A "Thesis tracker" (narrowed) | P2 | M |
| X5 | MC simple mode (one uncertainty-width control) and MC on Overview | NEW | P2 | S |
| X6 | Defaults v2 from N8 findings (e.g. ROIC-based fade, terminal reinvestment consistency g = RONIC × reinvestment) | NEW | P1 | M |
| X7 | Phase 5 residual income (banks/fintech), **if Q2 = yes** | todo phase 5 | P1/P3 | L |
| X8 | Peer-implied expectations: reverse DCF for every peer, as a scatter | ideas C | P2 | S |
| X9 | Event markers (10-K/10-Q filed dates) on the price-vs-value chart, plus snapshot markers | ideas A | P3 | S |
| X10 | Export valuation to XLSX/CSV (forecast, bridge, assumptions, provenance) | NEW | P3 | S |

Success signal: TKC ≥ 10, and at least one earnings season handled entirely in Mosa.

### Later: "find the next idea" (only if Now and Next hold)
| ID | Item | Origin | P | Effort |
|---|---|---|---|---|
| L1 | **Bulk universe ingest** (EDGAR bulk companyfacts nightly, about 1,000 US large/mid caps) | NEW (prerequisite) | P2 | L |
| L2 | Screener on margin of safety, price percentile and implied-vs-base-rate gap | ideas C/todo backlog | P2 | L |
| L3 | Fan chart of revenue/FCF with MC bands | ideas D | P3 | S |
| L4 | Two-ticker compare view | ideas D | P3 | M |
| L5 | Treasury-method dilution, preferred equity, lognormal MC distributions | model docs | P3 | M |
| L6 | Quality and risk panel (ROIC vs WACC, cash conversion, share creep) | ideas C | P3 | M |
| L7 | Second user / shared theses, **only if Q1 says so** | ideas E | P3 | L |

### Merge of existing open items
| Source item | Where it goes |
|---|---|
| todo: growth_path UI | Done |
| todo: heatmap click-to-apply only WACC×g | Core issue (P2); the axis fix belongs with J3 |
| todo: 422 path tested only against a mock | Core issue |
| todo: bundle 879 kB | System/design plan |
| todo: partial D&A, XOM | Core issues, Now |
| todo: phase 5 (5 items) | X7, gated on Q2 |
| todo backlog: screener | L2 |
| todo backlog: saved scenarios | Merged into N11/X1 (snapshots carry named scenarios) |
| todo backlog: segment XBRL, REIT, insurer | **Cut** (§9) |
| ideas 1 snapshots + attribution | N11 + X1 |
| ideas 2 watchlist | X2 |
| ideas 3 backtest | **N8 (promoted to Now)** |
| ideas 4 phase 5 | X7 |
| ideas 5 alerts | **Cut** |
| ideas 6 saved scenarios | N11/X1 |
| ideas 7 portfolio | **Cut** |
| ideas 8 screener | L2 (gated by L1, N8) |
| ideas A event markers / thesis tracker | X9 / X4 |
| ideas C peer-implied / quality panels | X8 / L6 |
| ideas D fan, waterfall, compare, URL, shortcuts | L3, waterfall is already the bridge table (could become a chart, design plan), L4, N5, cut shortcuts |
| ideas E collaboration | L7 / cut until Q1 |
| ideas F data | Core issues; analyst estimates cut |

---

## 8. Dependency graph

```mermaid
graph LR
  N1[N1 data layer in git + CI] --> N8[N8 calibration backtest]
  N1 --> N6[N6 freshness + /refresh]
  N2[N2 canonical value] --> N3[N3 verdict Overview]
  N4[N4 market-implied story] --> N3
  N6 --> N3
  N7[N7 TTFV instrumentation] -.measures.-> N3
  N11[N11 users ADR + snapshot store] --> X1[X1 snapshots + attribution]
  N5[N5 URL state] --> X1
  N6 --> X1
  X1 --> X2[X2 watchlist]
  N6 --> X2
  X1 --> X4[X4 thesis checks]
  X1 --> X9[X9 event + snapshot markers]
  N8 --> X6[X6 defaults v2]
  X6 --> X5[X5 MC simple mode]
  N3 --> X5
  N4 --> X8[X8 peer-implied expectations]
  L1[L1 bulk universe ingest] --> X3[X3 base rates]
  L1 --> L2[L2 screener]
  N8 --> L2
  X6 --> L2
  X2 --> L2
  Q2{{Q2 owners hold banks?}} --> X7[X7 phase 5 RI]
  Q1{{Q1 single user?}} --> N11
  Q1 --> L7[L7 second user]
```
Note: X3 can ship a v0 before L1 by using the ~15-ticker coverage set plus the peer sets already scored. The full version needs L1. This is the one place where a Later item feeds a Next item.

---

## 9. Cut list
| Item | Why cut | Revisit when |
|---|---|---|
| Portfolio view (ideas 7) | Contradicts scope.md ("portfolio tracking" out). Joint MC across holdings is L-sized and adds little to a buy decision | Never for v1 |
| Alerts (ideas 5) | scope.md out. Needs a scheduler and notification channel for a localhost app. The watchlist badge covers 80 % | Watchlist used weekly for 3 months |
| Collaboration / comments (ideas E) | Needs auth plus a shared DB, and contradicts "no multi-user" | Q1 = shared |
| REIT FFO model, insurer variant | Each is L, with no owner demand evidenced | A held position needs it |
| Segment-level XBRL | Full-filing XBRL parsing is a project of its own | Never for v1 |
| Paid analyst estimates | Breaks the free-data principle | Never |
| Keyboard shortcuts (ideas D) | Low value | — |
| Overview tab as it is today | Duplicate chart | Replaced by N3 |
| Disabled "Financials" tab | Dead UI and a name collision | Replaced by N9 |
| `docs/roadmap/todo.md` as a live tracker | Superseded by GitHub issues | Mark historical after the issue import |

---

## 10. Concrete designs for the Now items

### 10.1 N2 – Canonical value
Definitions (one place: a new `app/engine/verdict.py`, pure):
```
dcf_range   = {low: V(bear'), mid: V(live), high: V(bull')}
  where bear'/bull' = the live assumptions shifted by the same deltas the
  defaults use between base and bear/bull (scenarios(a) in defaults.py)
rel_range   = relative.relative_value  (unchanged)
value_range = blend(dcf_range, rel_range, w)           # relative.blend
mos         = 1 - price / value_range.mid
```
API: make `/relative` accept the live assumptions so the blend uses them:
```
POST /api/companies/{t}/relative   body {assumptions: Assumptions, dcf_weight: float}
  -> same payload as today; `dcf` comes from the live assumptions
GET  stays for back-compat (defaults), deprecated
```
UI: header tile shows `Mosa value $X (range $L–$H)`. The scenario chip is renamed "Scenario-weighted", or dropped from the header and kept on the DCF tab. The football field DCF bar and PriceValueChart's band read from the same `value_range`.

### 10.2 N3 – Verdict-first Overview (default tab)
Numbers below are illustrative; only the $147 base / $270 price pair comes from `web/src/fixtures/company.json`.
```
┌──────────────────────────────────────────────────────────────────────┐
│ AAPL  Apple Inc.            $270.40   as of 2026-11-19 · 10-Q 2026-10-31│
│ ── VERDICT ───────────────────────────────────────────────────────── │
│  OVERVALUED  price is 38% above Mosa's mid value                      │
│  [====L====M=====H]··············▲ price                             │
│   $128     $162   $196          $270                                  │
│  P(value > price) 7%   · price at 93rd pct of your distribution       │
│  Trust: ●●●○ (1 warn: NWC fallback FY2021)                            │
│ ── WHAT THE PRICE ASSUMES ───────────────────────────────────────── │
│  10y revenue CAGR 9.8%   vs 3y actual 4.1%  ▲ +5.7 pt                 │
│  or target EBIT margin 44%  vs 5y avg 30.9% ▲ +13 pt                  │
│ ── FOOTBALL FIELD ────────────────  ── PRICE VS VALUE (5y) ──────── │
│  DCF        ├──■──┤                    (existing chart)               │
│  P/E peers     ├─■─┤                                                  │
│  52w                  ├───■──┤                                        │
│ [Tune assumptions →DCF]  [Stress-test →Monte Carlo]  [Save thesis]    │
└──────────────────────────────────────────────────────────────────────┘
```
Verdict buckets (configurable thresholds; descriptive words only, never buy/sell): MoS at or above the Undervalued threshold → "Undervalued"; between the two thresholds → "Fair"; at or below the Overvalued threshold → "Overvalued". The shipped defaults are ±20% on MoS, editable in Settings (#215). A small positive margin inside the band is "Fair", with the margin stated in the sentence ("margin of safety 8%"). If any `critical` data flag is present → "Not enough reliable data" and no bucket. The MC line uses a server-side default MC run (n = 2,000, seed fixed) returned with the verdict, so Overview needs no extra click.

API: `POST /api/companies/{t}/verdict` body `{assumptions, dcf_weight}` →
```ts
interface Verdict {
  price: number; as_of: string;
  value: { low: number; mid: number; high: number };
  mos: number; bucket: 'undervalued' | 'fair' | 'overvalued' | 'insufficient_data';
  mc: { prob_above_price: number; price_percentile: number | null; n: number } | null;
  implied: { variable: ReverseKey; implied: number; history: number | null; history_label: string }[];
  trust: { score: 0 | 1 | 2 | 3 | 4; flags: { field: string; severity: 'warn' | 'critical'; msg: string }[] };
}
```

### 10.3 N4 – Market-implied story
Reuses `ValuationResult.reverse` (already returned). History comparators come from `company.history` and `default_provenance`: revenue growth vs 3y CAGR; target margin vs the 5y average EBIT margin; WACC vs the computed WACC. Output is at most 2 sentences, sorted by `|implied − history| / history_spread`, and only solved variables are shown. Pure TS helper `impliedStory(reverse, history): StoryLine[]` with vitest cases (unsolved, negative growth, missing history).

### 10.4 N5 – URL state
`/c/AAPL?a=<base64url(deflate(JSON(diff vs defaults.base)))>&tab=dcf`. Encode only the fields that differ from the base defaults, which keeps URLs short. On load: decode, validate against `company.limits` (clamp), then `init` the store with the patched base. A schema version prefix `v1.` allows migration. With CompressionStream and no dependency, the expected size is under 200 chars for typical edits.

### 10.5 N6 – Freshness strip and `/refresh`
Add to the `/companies` payload:
```json
"data_version": {"normalizer": 7, "latest_filing": {"form": "10-Q", "filed": "2026-10-31", "period_end": "2026-09-27", "accn": "0000320193-26-000105"},
                 "fundamentals_cached_at": "2026-11-20T08:12:00Z", "prices_as_of": "2026-11-19"}
```
`POST /api/companies/{t}/refresh` evicts `routes._ctx[t]`, `relative._cache[t]` and the on-disk companyfacts/prices entries, then rebuilds. It returns the new `data_version`. The UI strip sits under the header: `Fundamentals: 10-Q for Q3 FY26 (filed Oct 31) · Prices: Nov 19 · cached 2 h ago [Refresh]`.

### 10.6 N8 – Calibration backtest
Script `scripts/backtest_defaults.py` (offline, cached EDGAR) over the coverage set (~15 tickers):
1. For each 10-K filed date t in the last 10 years: build point-in-time fundamentals (facts with `filed ≤ t`, the same rule as `multiples.historical_multiples`), price P_t, rf_t (FRED history), beta from the 5y prior.
2. `derive_assumptions` → scenarios → V_bear, V_base, V_bull.
3. Record `ratio = V_base / P_t`, `in_band = V_bear ≤ P_t ≤ V_bull`, forward 1y/3y total return and excess return vs SPY.
4. Report (markdown + CSV into `DATA_DIR/backtest/`): median ratio by ticker and year, Spearman ρ(ratio, 3y excess), and band hit rate.
Decision rule: see §4. Bias outside 0.8–1.25 means X6 is mandatory before L2.

### 10.7 N11 – Snapshot store v0 (after ADR 012)
SQLite table in the existing cache DB:
```sql
CREATE TABLE snapshot (
  id INTEGER PRIMARY KEY, ticker TEXT NOT NULL, name TEXT, note TEXT,
  created_at TEXT NOT NULL, assumptions_json TEXT NOT NULL, mc_config_json TEXT,
  price REAL NOT NULL, value_low REAL, value_mid REAL NOT NULL, value_high REAL,
  data_version_json TEXT NOT NULL, user_id TEXT NOT NULL DEFAULT 'local');
```
`user_id` defaults to `'local'` so a second user costs a migration-free column, not a redesign.
Endpoints: `POST /api/snapshots`, `GET /api/snapshots?ticker=`, `GET /api/snapshots/{id}`, `DELETE /api/snapshots/{id}`, and in Next `POST /api/snapshots/{id}/rerun`.

**X1 attribution (Next)**: evaluate `dcf_core` while swapping one input group at a time from *then* to *now*, in a fixed order: (1) base fundamentals (revenue, margins, D&A/capex history in `BaseInputs`), (2) net debt and cash, (3) share count, (4) macro (rf, so WACC), (5) user assumption edits. Report `Δvalue_k = V_k − V_{k−1}`. MoS change additionally splits out price. Order dependence is noted in the UI. A Shapley average over the 5! orders (120 evaluations, under 50 ms) is the upgrade if the order matters in practice.

---

## 11. Open questions that change the plan
- **Q1. Single user, or will a friend or colleague use Mosa?** This decides auth, `user_id`, and whether L7 exists. Default if unanswered: single user with a `'local'` key.
- **Q2. Do the owners hold or want to hold banks or fintechs (SOFI)?** Yes means phase 5 (X7) moves to P1 Next. No means P3 Later.
- **Q3. Is "publish Mosa for others" ever a goal?** If yes, the competitor analysis in §4 becomes fatal, and the market plan, not this one, should drive priorities.
- **Q4. Acceptable cold-load budget?** This plan assumes 60 s. If the owners accept 2 minutes, N7 drops to P3.
