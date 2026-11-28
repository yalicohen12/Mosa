# 12 – Product surfaces and the unified roadmap

> **Tracking issue:** [#412](https://github.com/yalicohen12/Mosa/issues/412) lists every issue in §6 by phase. Earlier sequencing: [00-master-plan.md](00-master-plan.md). Interface plan in progress: [11-ui-ux-refresh.md](11-ui-ux-refresh.md).

Status: plan, 2026-11-25, `dev` @ ae7d82e. Sources: an inventory of every route, store and endpoint in the app; a sweep of every open item in plans 00–11, their eleven tracking issues and #389; and the fUdesIgn skills (`marketing-ui`, `dashboard-ui`, `forms-ui`, `components-ui`, `mobile-ui`, `motion-ui`, `accessibility`, `design-system`, `ux-foundations`, `design-review`). This page does two things:

1. It designs the surfaces Mosa is missing: a **landing page**, a **main dashboard**, a **settings hub**, and the pages around them (app bar, watchlist, help, about, error pages, export).
2. It merges **every open item from plans 00–11** (126 work items) and the 18 new ones (#394–#411) into **one phased roadmap** with one reference table.

**Work is tracked in issues, not here.** Update this page when a decision changes.

## TL;DR

1. **Mosa is a strong engine with three pages around it.** The app has a search page, a company page, Journal, Methodology, Glossary and a one-form Settings page. It has no global navigation, no overview for a returning user, no page that explains Mosa to someone who has not installed it, and no single place for preferences or user data.
2. **Plan 11 Phase A comes first and keeps going** (one theme, one value, focus never hidden). #358 and #359 are fixed on `dev`, and the theme toggle from #49/#191 shipped in #393 (their token clean-up rides with #372). Everything below builds on its shell (ADR 031) and theme (ADR 032).
3. **New surfaces, in order of value:** the app bar (#394) → the Home dashboard (#402 API, #403 page, with #380 inbox and #189 table) → the settings hub (#395–#401) → help and error pages (#408, #409) → the landing page (#406, needs the owners for hosting and #3 for the licence).
4. **Two decisions:** ADR 033 splits settings storage (anything that changes a value goes to `mosa.db`, device preferences to the browser); ADR 034 builds the landing page from this repo as a second static Vite entry with the app's tokens, no new framework.
5. **One roadmap, seven phases** (§6): 0 Hygiene → A Trust (plan 11 A) → B Shell and settings → C Home and memory → D Mobile and forms → E Reach (landing, demo, launch) → F Depth (engine, interaction, platform) → G Gated (AI layer, hosting, offline). §7 indexes all 144 open work items to a phase.

---

## 1. Brief and constraints

| | |
|---|---|
| Product goal | A user knows what a stock is worth and how wrong they could be, quickly and with trust (plan 11 §1). |
| Users | Self-directed retail investors judging margin of safety on US large and mid caps; desk first, phone second (PRODUCT.md). |
| Hosting | Self-hosted, single user, no account (ADR 012, ADR 021). A hosted tier is gated (plan 03 §11). |
| Honesty rules | No advice, no certainty, every number explainable, no invented testimonials or usage data (PRODUCT.md). |
| Design rules | "The Analyst's Ledger" (DESIGN.md), one user-chosen theme per page (ADR 032), WCAG 2.2 AA. |
| Engineering rules | Controller → service → repository (ADR 019), pydantic contracts with generated types (ADR 020), small PRs to `dev`, no `any`. |

What this rules out: accounts, sync between devices, email or push alerts, social proof that is not checkable, and anything that reads as a recommendation to buy or sell.

## 2. What exists today

Routes (`web/src/main.tsx:27-35`): `/` search, `/c/:ticker/:tab?` company, `/methodology`, `/glossary`, `/settings`, `/journal`, `*` NotFound (`web/src/components/Shell.tsx:25`).

| Surface | Today | Gap |
|---|---|---|
| Navigation | A "← Search" link on each page, footer links, ⌘K palette without Settings or Journal (`CommandPalette.tsx:46`) | No app bar; pages are hard to find |
| Home | Title, search box, up to 8 recent chips, the watchlist panel (`SearchPage.tsx:9-30`) | No overview of what changed; nothing on first run |
| Settings | One form: verdict thresholds, stored in `user_settings` via `/api/settings/verdict` (`SettingsPage.tsx:45`) | Scenario weights are memory-only (`scenarioWeights.ts:10`); drafts, recents and the notice cannot be reset; no theme, density or shortcut settings |
| User data | Watchlist, journal, snapshots, scenarios, peer sets in `mosa.db`; drafts and recents in localStorage | No export or import of everything; snapshots and scenarios listed per ticker only |
| Data status | `/api/system/status` and `/api/system/rates` exist with no UI | Failures all look alike |
| Help | Methodology, Glossary, a `?` shortcut dialog | No getting started, FAQ or troubleshooting |
| Errors | Plain NotFound and ErrorBoundary, inline company errors | No API-down, unknown-ticker or unsupported-company pages |
| Public face | README only | No landing page; no About, privacy or licence page |
| Unused backend | `valuation_rows` and `jobs` tables (`0001_init.sql`), `/companies/{t}/events`, `/baserates` (market-wide) | Natural feeds for Home, the screener (#46) and the inbox |

## 3. Target sitemap

```
Public site (static, ADR 034)
  /                      Landing: what Mosa is, proof, install, FAQ          #406, #407

App (one app bar on every page, #394)
  /                      Home dashboard: KPIs, since you last looked, watchlist, recents   #403, #402, #380, #189, #404
  /watchlist             Full watchlist: sort, filter, bulk actions, CSV            #405 (several lists: #46)
  /c/:t/{summary|value|odds|peers|financials|quality|notes}    Company (ADR 031, #363)
  /journal               Theses and calibration (exists)
  /compare?t=…           Compare 2–4 companies (#142, P3)
  /explore               Screener over valuation_rows (#46 + #132, P3)
  /help[/:topic]         Getting started, shortcuts, FAQ, troubleshooting           #408
  /methodology  /glossary                                                         (exist)
  /settings/:section     appearance | valuation | keyboard | data | sources | integrations | about    #395–#401
  404, API down, unknown ticker, unsupported company                              #409
```

App bar, desktop: `Mosa · [Search ticker or company… ⌘K] · Home · Watchlist · Journal · Help · Settings · ◐`. Phone: `Mosa · 🔍 · ☰`, the menu as a sheet, and the company bottom tab bar (#379) as the only bottom bar. One `NAV` array drives the bar, the palette's "Go to" group and `document.title`, like `VIEWS` in ADR 031.

## 4. Surfaces

### 4.1 Landing page (#406, #407; ADR 034)

**Goal and CTA.** Goal: run Mosa. One primary label everywhere: **"Run Mosa on your machine"**, which jumps to the install section (copyable `docker compose` and `uv` commands). "Try the demo" is a secondary text link once the fixtures demo (#20) is live. Self-serve order from `mkfound-page-narrative.md`, adapted because there are no customers to quote:

| # | Section | Content | Pattern |
|---|---|---|---|
| 1 | Hero | h1 (6–12 words, what and for whom), e.g. "Stock valuation with error bars, on your own machine"; a one-line subhead; the CTA; a real crop of the Summary view (#407) | `mksect-hero.md` |
| 2 | Checkable proof | Backtest calibration (`docs/validation/`), "every number traced to an EDGAR filing" (ADR 030), open source, free data sources, no account and no telemetry. Each claim links to its evidence. | `mksect-social-proof.md`, `mkfound-cta-and-conversion.md` (evidence grades) |
| 3 | Four features | A distribution, not a number · What the price implies (reverse DCF) · Every number has a source · Your work stays yours. Each with a real product crop, no icon-tile grid. | `mksect-features-and-bento.md` |
| 4 | How it works | ① SEC filings and prices → ② your assumptions in three scenarios → ③ a value range and the odds | plan 11 §3.2 |
| 5 | Install | Docker and uv commands, requirements, the SEC user-agent note | — |
| 6 | FAQ / objections | Is this advice? How accurate is it? Where does the data come from? What does it cost? What leaves my machine? Which companies work? | `mksect-faq-and-objections.md` |
| 7 | Final CTA band and footer | The same CTA; licences (#3), data terms, privacy and accessibility statements (shared with #401), GitHub | `mksect-footer.md`, `mkstyle-dark-sections.md` |

**Style.** The app's tokens and system type (DESIGN.md), the teal accent used once per view, one inverse band at most, one motion moment (the hero distribution drawing in, ≤ 600 ms, removed under reduced motion). Run the plan against `mkstyle-generated-default-tells.md` before building: no purple gradients, gradient text, eyebrow chips or emoji icons.

**Floor.** LCP ≤ 2.5 s with the hero image in the HTML (`fetchpriority="high"`, AVIF), CLS ≤ 0.1, landmarks and a skip link, one h1, OG image 1200×630 with alt text (`mkperf-*`, `mkfound-accessibility-floor.md`). Review with `mkref-review-rubric.md` (ship at ≥ 80%).

**Owners decide:** the domain and hosting (GitHub Pages is the default), and the licence text (#3). Until then the page can be built and reviewed on a preview URL.

### 4.2 Home dashboard (#403, #402, #380, #189, #404, #139)

Dashboard type: **strategic review**, read once a day or week, not monitored (`found-dashboard-types.md`). Order follows the KPI pyramid (`found-scanning-kpi-pyramid.md`): the four numbers, then what changed, then the list.

```
┌ AppBar ────────────────────────────────────────────────────────────────────────────────────────────────┐
│ Good to see you · last visit Nov 14                                                                     │
│ ┌ Watchlist 12 ┐ ┌ Verdict mix ──────────┐ ┌ New filings 3 ┐ ┌ Theses kept current 7/10 ┐              │
│ │ +2 this month│ │ 4 under · 6 fair · 2 over│ │ since Nov 14 │ │ 2 due this month          │              │
│ └──────────────┘ └────────────────────────┘ └──────────────┘ └──────────────────────────┘              │
├ Since you last looked (#380) ──────────────────────────────────────────────────────── [Mark all seen] ┤
│ ● MSFT  10-Q filed Nov 3 · value $459 → $471 (+2.6%) · still Fair                       [Review →]     │
│ ● AAPL  verdict Fair → Overvalued on Nov 18 (price +9%)                                  [Review →]     │
│ ○ 2 theses due for review                                                                [Journal →]    │
├ Watchlist (#189) ─────────────────────────────────────────── Sort [Premium ▾] [All | Filed since ▾] ───┤
│ Company   Verdict      Range (bear–bull) vs price       Value   Price   Δ since snapshot               │
│ …top 10 rows…                                                                    [Open watchlist →] │
├ Recent [KO ● Fair] [NVDA ▲ Over] …                  Rates: 10y 4.1% · breakeven 2.3% · Baa 1.6% (#404) ┤
└ footer ──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **One call:** `GET /api/home` (#402) returns every module, so the page has no per-ticker fan-out. Verdict changes are recorded when the watchlist is valued: on demand now, nightly after #132. "Theses due" comes from #124.
- **States** (`data-loading-empty-error-states.md`, `cpfound-state-matrix-and-async-states.md`): skeletons in the final layout; per-module errors that do not blank the page; stale-while-revalidate with a freshness line (`data-timestamps-freshness.md`).
- **First run** (#139): no watchlist and no recents → a welcome module in place of the KPI strip: what Mosa does in one sentence, three example companies (one profitable, one bank, one loss-maker), "How Mosa works", and the data/privacy line. The first-visit notice (#361) stays in the flow.
- **Phone:** the KPI strip becomes a 2×2 grid; the inbox comes first; watchlist rows become two-line cards (`mofound-lists-and-cards.md`).
- **Colour:** blue and orange only for valuation, neutral for deltas and rates (#383, `color-semantic-status.md`). No sparkline without an axis label or a summary (#377).
- **References:** `ref-investing-valuation-tools.md`, `data-kpi-stat-card.md`, `data-activity-timeline.md`, `data-delta-trend-indicators.md`, `prog-stale-while-revalidate.md`; score with `ref-design-review-rubric.md` (≥ 80%).

### 4.3 Settings hub (#395 shell; sections #396–#401; ADR 033)

| Section | Settings | Storage | Save model | Issue |
|---|---|---|---|---|
| Appearance | Theme (System/Light/Dark), density, motion (follow system / reduce), chart patterns, live preview | localStorage, applied before paint | Instant, undo toast | #396 (theme shipped in #393) |
| Valuation | Verdict thresholds, scenario weights, default Monte Carlo runs, required MoS (after #126); preview of verdict changes | `user_settings` | Explicit Save with preview | #397 |
| Keyboard | Shortcut list, single-key shortcuts on/off | localStorage | Instant | #375 |
| Your data | Export/import everything, storage by location, clear drafts and recents, show the notice again | `mosa.db` and localStorage | Typed confirmation for replace-all, undo elsewhere | #398 |
| Data and sources | SEC user agent present, cache, rate limits, rates as-of, refresh Damodaran, clear cache | read-only + actions | Per action | #399 |
| Integrations | MCP URL and config, CLI commands | read-only | Copy | #400 |
| About | Version, licences, data terms, privacy, accessibility statement | static | — | #401 |

Layout: a section list on the left at ≥ 1024 px, list → detail on phones with Back and scroll restore (`monav-contextual-modes-and-state-restore.md`). Each section is one column of fieldsets with legends (`ffound-layout-single-column-grouping.md`). Radios for 2–5 exclusive choices, a switch only for instant on/off (`finput-choice-controls.md`). Errors appear per field and in a summary that takes focus (`fvalid-*`). Every default must pass the test in `uxeth-choice-architecture-and-dark-patterns.md`: would the user choose it if asked plainly? Score with `fref-form-review-rubric.md` (≥ 80%).

### 4.4 Watchlist page (#405)

The full table behind the Home module: sort, filter chips (verdict, new filing, red flag, sector), multi-select with Mark seen / Remove (with undo) / Snapshot all, and CSV of the visible rows. Phone: cards with an overflow menu (#385). Several lists (#46) come after the jobs work (#132). References: `data-table-interaction.md`, `data-table-layout-and-typography.md`, `comp-filter-bar-chips.md`, `cpctl-virtualised-lists-and-tables.md`, `mofound-tables-on-mobile.md`.

### 4.5 Help, onboarding and status (#408, #411, #399)

- **Help center** (#408): Getting started, Keyboard shortcuts (the same source as the `?` dialog), FAQ, Troubleshooting (SEC user agent, rate limits, unsupported filers, stale data), links to Methodology and Glossary; every entry searchable from ⌘K. Copy follows `uxwrt-ux-writing-and-content-design.md`.
- **Guided first valuation** (#411, P3): five anchored steps behind `?guide=1`, skippable and resumable (`comp-onboarding-and-notices.md`). It replaces the coach marks in plan 05 §8.4.
- **Notifications:** in-app only. The inbox on Home *is* the notification centre. OS, email and ntfy alerts (plan 10 §8.4) stay cut, as plan 01 §7 decided: they need a background process and a delivery channel that a single-user local app does not have.

### 4.6 Errors, export and about (#409, #410, #401)

- **Error and edge pages** (#409): 404, API unreachable, unknown ticker (did-you-mean from the universe), unsupported company (why, what still works, the tracking issue). One `StatePage` component; focus moves to the heading.
- **Export menu** (#410): `.mosa.json`, Excel, Markdown (#179), PDF tear sheet (print stylesheet first), CSV, share card, in one menu-button in the company header.
- **About** (#401): version, licences (#3), data terms, privacy and accessibility statements (`alaw-accessibility-statement.md`). The landing page reuses the same text.

## 5. Decisions

- **ADR 033 – Settings storage split** (decided 2026-11-25). A setting that can change a value, verdict or exported file is stored in `user_settings` in `mosa.db` and read by the API, the CLI and the MCP server alike. A setting that only changes how this browser renders (theme, density, motion, shortcuts) is stored in localStorage under one versioned key and applied before paint. Why: valuations must reproduce across surfaces; display preferences belong to the device.
- **ADR 034 – Landing page from this repo** (decided 2026-11-25). The landing page is a second Vite entry (`web/site/`) that renders static HTML with the app's tokens and type and no client framework at runtime. It deploys to GitHub Pages beside the fixtures demo. Why: one design system, one CI, and no new dependency. A separate site generator is only worth it once there are many content pages. The hosting target and domain stay with the owners (`needs-owner`).

## 6. Unified roadmap

Each item is a small PR to `dev`, gated by tests, CI and a gate run (light and dark, 1440 and 390), as in plan 11 §6. Phases overlap where the work does not conflict. Engine work (F) can run alongside A–D.

| Phase | Goal | Issues (new in **bold**) | Exit criterion |
|---|---|---|---|
| **0 Hygiene** | The trackers tell the truth | Done 2026-11-25: unticked #119, #122–#124, #181–#183 and #185 in #198–#200, and added #155 to #389. Left: #46 and #120 stay ticked as partial (their remaining scope is in phases F); close #70 into #69, #71 into #149, #189 into #380 once those land; write ADR 014 when #3 is decided | Every open item sits in exactly one phase here |
| **A Trust** (plan 11 A) | One theme, legible charts, one value, focus never hidden | ~~#358~~ ~~#359~~ (on `dev`), theme toggle of #49/#191 (#393) · #360 · #361 · #362 · #68 · #365 · #366 · #367 · #363 · #373 | Plan 11 §7 gate metrics for Phase A |
| **B Shell and settings** | Every page reachable; preferences in one place | **#394** · **#395** · **#396** · **#397** · **#401** · #375 · #376 · #364 · #141 · #65 · #69 · #374 · #369 · #174 · #372 with the rest of #49 and #191 · #383 · #151 · #152 · #382 · #137 · #138 · #381 | Forms rubric ≥ 80% on Settings; palette reaches every page |
| **C Home and memory** | A returning user sees what changed | #132 · #124 · **#402** · **#403** · #380 · #189 · #139 · **#404** · **#405** · **#398** · #143 · #342 | Dashboard rubric ≥ 80% on Home; export → import round trip passes |
| **D Mobile and forms** (plan 11 C) | Phones are first class | #58 · #379 · #155 · #370 · #59 · #378 · #153 · #371 · #368 · #385 · #140 · #377 · #175 | Mobile and forms rubrics ≥ 80% |
| **E Reach** | People can find, try and install Mosa | #3 · **#406** · **#407** · #19 · #20 · #21 · #32 · **#408** · **#409** · **#399** · **#400** · **#410** · #179 · #30 · #136 · #131 · #166 · #125 · #127 · #25 | Marketing rubric ≥ 80%; launch checklist in #32 |
| **F Depth** | Better numbers, smoother interaction, harder platform | Engine: #157 #158 #159 #160 #161 #162 #163 #164 #165 #195 #126 #134 #321 · Interaction (plan 11 D + 06): #384 #64 #192 #388 #63 #386 #387 #149 #144 #145 #146 #190 #119 #123 · Platform: #76 #147 #148 #154 #133 #176 #61 #120 #122 · Features: #102 #178 #180 #142 **#411** · Ops: #188 · #46 | Plan 00 §5 guardrails hold (bundle, TTFV, test time) |
| **G Gated** | Only when a gate opens | AI layer #113 #114 #115 #177 (ADR 015, `status:deferred`) · hosted and pricing #27 #28 #31 #33 · offline #193 · education #130 #185 #186 #187 · data breadth #181 #182 #183 #284 | The gate named in plan 00 §4 or plan 03 §11 |

**Recommended next ten PRs:** #360 → #361 → #362 → #373 → #365 → #366/#367 → **#394** → #363 → **#395 + #396** → **#402**.

## 7. Reference index

### 7.1 Every open item by phase

| Phase | Count | Items |
|---|---|---|
| A | 9 open (+ #358, #359 fixed on `dev`) | #360 #361 #362 #363 #365 #366 #367 #68 #373 |
| B | 24 | #394 #395 #396 #397 #401 #375 #376 #364 #141 #65 #69 #374 #369 #174 #372 #49 #191 #383 #151 #152 #382 #137 #138 #381 |
| C | 12 | #132 #124 #402 #403 #380 #189 #139 #404 #405 #398 #143 #342 |
| D | 13 | #58 #379 #155 #370 #59 #378 #153 #371 #368 #385 #140 #377 #175 |
| E | 20 | #3 #406 #407 #19 #20 #21 #32 #408 #409 #399 #400 #410 #179 #30 #136 #131 #166 #125 #127 #25 |
| F | 43 | see §6 row F |
| G | 19 | #113 #114 #115 #177 #27 #28 #31 #33 #193 #130 #185 #186 #187 #181 #182 #183 #284 #128 #197 |
| Merge into another | 2 | #70 → #69, #71 → #149 |

Two items have no phase of their own: #128 (embed widget) rides with #30 in G, and #197 (small company-page polish) is split between #361 and #139.

### 7.2 Plan items with no issue (file when their phase starts)

Engine: 08 M8, M9, C9 (kept plan-only on purpose). Features: 10 §2.2 Explain this valuation, §2.5–2.8 (AI, with #113), §3.4 foreign filers, §3.6 consensus, §5.2 expected-return column, §5.4 guidance check, §5.5 pre-commitment card, §8.3 broker import (cut). Interaction: 06 §3.7, §8.3, §9, §15 J. Platform: 04 §17 D2 dependency audit, D4 wheel with bundled SPA, E multi-user; 07 §14 TypeScript engine research. Business: 02 §9 item 18 hosted feasibility, 03 §8 B1 NOTICE and CLA.

### 7.3 Plans and ADRs

| Plan | Use it for |
|---|---|
| [00](00-master-plan.md) | Phases 0–6, guardrails (§5), gates |
| [01](01-product-strategy-and-roadmap.md) | Vision, north star (§6), Now/Next/Later and the cut list (§7, §9) |
| [02](02-market-intelligence.md) | Positioning (§5), licensing (§6), distribution (§7): landing copy |
| [03](03-business-model-and-go-to-market.md) | Compliance (§7), launch (§9), gates (§11) |
| [04](04-system-architecture.md) | Jobs (§7), observability (§8), phased roadmap (§17) |
| [05](05-design-system-and-ux.md) | Screens (§6), states (§9); superseded by 11 where they conflict |
| [06](06-motion-and-interaction-design.md) | Live loop (§3), gauge (§7), gestures (§10), keyboard (§13) |
| [07](07-modern-web-platform.md) | Bundle (§4), CWV (§5), security headers (§12), PWA (§13) |
| [08](08-valuation-engine-review.md) | Methodology M1–M12, capabilities C1–C10 |
| [09](09-app-bugs-and-behaviors.md) | Remaining behaviour enhancements (§3) |
| [10](10-features-and-capabilities.md) | AI layer (§2), decision support (§5), workflow (§6), education (§7) |
| [11](11-ui-ux-refresh.md) | Shell (§3), design system (§4), findings (§5), acceptance metrics (§7) |

ADRs in [`docs/architecture/decisions.md`](../architecture/decisions.md): 012 who Mosa is for, 015 AI layer, 017 user-owned data, 018 `mosa.db`, 019 layering, 020 API contract, 025 MCP and CLI, 030 provenance, 031 navigation, 032 theming, **033 settings storage**, **034 landing page**. ADR 014 (licence) is referenced in plan 00 but not yet written; it waits on #3.

### 7.4 fUdesIgn patterns per surface

All under `plugins/<plugin>/skills/<skill>/references/patterns/` in [fUdesIgn](https://github.com/YehudaBriskman/fUdesIgn).

| Surface | Patterns |
|---|---|
| Landing | marketing-ui: `mkfound-page-narrative`, `mkfound-cta-and-conversion`, `mkfound-accessibility-floor`, `mksect-hero`, `mksect-social-proof`, `mksect-features-and-bento`, `mksect-faq-and-objections`, `mksect-footer`, `mkstyle-display-type-pairing`, `mkstyle-colour-art-direction`, `mkstyle-dark-sections`, `mkstyle-scroll-motion`, `mkstyle-generated-default-tells`, `mkperf-lcp-and-hero-media`, `mkperf-web-fonts`, `mkperf-seo-headings-and-metadata`, `mkref-anti-patterns-gallery`, `mkref-review-rubric` |
| Home dashboard | dashboard-ui: `found-dashboard-types`, `found-scanning-kpi-pyramid`, `found-overview-filter-details`, `data-kpi-stat-card`, `data-activity-timeline`, `data-delta-trend-indicators`, `data-verdict-rating-badges`, `data-timestamps-freshness`, `data-loading-empty-error-states`, `prog-stale-while-revalidate`, `prog-loading-states`, `color-semantic-status`, `ref-investing-valuation-tools`, `ref-fintech-money-dashboards`, `ref-design-review-rubric`; components-ui: `cpfound-state-matrix-and-async-states` |
| App bar and navigation | dashboard-ui: `comp-app-shell-navigation`, `comp-command-palette-search`, `comp-keyboard-shortcuts-focus`, `comp-entity-links-and-hover-previews`; mobile-ui: `monav-bottom-nav-tabs-drawers`; accessibility: `a11y-structure-landmarks-headings`, `a11y-keyboard-focus-order` |
| Settings | forms-ui: `ffound-layout-single-column-grouping`, `ffound-labels-hints-placeholders`, `finput-choice-controls`, `finput-money-number-phone`, `fflow-submit-buttons-and-double-submit`, `fvalid-timing-and-inline-errors`, `fvalid-error-summary-and-focus`, `fref-form-review-rubric`; mobile-ui: `monav-contextual-modes-and-state-restore`; design-system: `dstoken-theming-multi-brand`, `dstoken-dark-mode-generation`; dashboard-ui: `found-density-modes`; ux-foundations: `uxeth-choice-architecture-and-dark-patterns` |
| Watchlist | dashboard-ui: `data-table-interaction`, `data-table-layout-and-typography`, `data-cards-vs-tables-vs-lists`, `comp-filter-bar-chips`, `prog-optimistic-ui-and-undo`; components-ui: `cpctl-virtualised-lists-and-tables`; mobile-ui: `mofound-tables-on-mobile`, `mofound-lists-and-cards` |
| Help, onboarding, errors | dashboard-ui: `comp-onboarding-and-notices`, `found-progressive-disclosure`, `found-methodology-explainability`, `found-microcopy-for-data`; ux-foundations: `uxwrt-ux-writing-and-content-design`, `uxres-information-scent-and-ia-methods` |
| Export and data | components-ui: `cpover-popover-menu-tooltip`, `cpover-toast-and-feedback`, `cpover-dialog-focus-and-dismissal`; dashboard-ui: `comp-sharing-and-permissions`; forms-ui: `finput-file-upload` |
| About | accessibility: `alaw-accessibility-statement`, `alaw-legal-landscape` |
| Every surface | accessibility: `a11y-wcag22-aa-map`, `atest-automated-axe-playwright`; motion-ui: `mfound-purpose-and-frequency`, `mfound-reduced-motion-vestibular`; design-review (capture, gate, lint) |

## 8. Acceptance metrics

Plan 11 §7 holds for every app page, including the new ones. In addition:

- Home: dashboard rubric ≥ 80% at 1440 and 390 in both themes; `/api/home` p95 < 300 ms for 50 watchlist items; CLS ≤ 0.1.
- Settings: forms rubric ≥ 80%; every section reachable by URL, palette and keyboard; export → import round trip reproduces all user data.
- Landing: marketing rubric ≥ 80% with no must-check at 0; LCP ≤ 2.5 s and CLS ≤ 0.1 on a mid-range phone; axe clean.
- Navigation: every page in `NAV` is reachable from the app bar and ⌘K; no orphan route.
- Process: every open issue appears in exactly one phase of §6.
