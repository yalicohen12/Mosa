# 00 – Master plan: system, product, market and design

Status: proposal, 2026-11-20. This page combines the eleven plans in this folder into one direction. The plans are design references. **Work is tracked in [GitHub issues](https://github.com/yalicohen12/Mosa/issues)**: every actionable item in every plan is an issue, labelled `type`, `area:*`, `priority:P0–P3` and `effort:S/M/L`. Core items migrated from `todo.md` are tracked in [#198](https://github.com/yalicohen12/Mosa/issues/198); each plan has its own tracking issue (table below), labelled `plan`.

## TL;DR
1. **Mosa's engine is ahead of its product.** DCF, reverse DCF, sensitivity, relative and Monte Carlo all work and are fast. But the UI gives three different "values" for one stock, never states a verdict, and loses your edits. The "live" sliders don't update during a drag.
2. **Trust comes before features.** One P0 bug inflates the value of every profitable low-margin company 2–3x ([#6](https://github.com/yalicohen12/Mosa/issues/6)). The four engines disagree on the same inputs ([#81](https://github.com/yalicohen12/Mosa/issues/81)). Nobody has checked whether the defaults are right ([#2](https://github.com/yalicohen12/Mosa/issues/2)). Fix these first, or every later feature amplifies wrong numbers.
3. **The white space is real but narrow.** None of the 14 tools we mapped shows a probability distribution of intrinsic value. Monte Carlo margin of safety is a feature, not a moat. The defensible position is **open, reproducible valuation**, and that needs a LICENSE, which the repo doesn't have ([#3](https://github.com/yalicohen12/Mosa/issues/3)).
4. **Data licensing sets the business model.** EDGAR and FRED are free to reuse; yfinance is personal-use only. So the next 6 months are **self-hosted, open source, distribution-led**: Docker, a fixtures demo, Show HN, MCP server, shareable valuation files. A hosted or paid tier is gated behind a licensed price feed, a lawyer review and traction.
5. **Sequence:** Unblock → Trust → Verdict and design system → Memory (persistence) → Reach (launch) → Depth (quality, base rates, financials, LLM explainers) → Hosted (gated). 197 issues: 6 P0, 112 P1, 62 P2, 17 P3.

---

## 1. The plans

| # | Plan | Lens | Headline | Tracking |
|---|---|---|---|---|
| 01 | [Product strategy and roadmap](01-product-strategy-and-roadmap.md) | vision, audit, pre-mortem, MVP | One canonical value; trust the defaults; "theses kept current" north star | [#199](https://github.com/yalicohen12/Mosa/issues/199) |
| 02 | [Market intelligence](02-market-intelligence.md) | competitors, positioning, segments | 14-tool feature matrix; MC distribution is white space; no LICENSE = no moat | [#200](https://github.com/yalicohen12/Mosa/issues/200) |
| 03 | [Business model and go-to-market](03-business-model-and-go-to-market.md) | revenue, pricing, unit economics, compliance | AGPL core → free share pages → Pro $10/mo, Creator $29/mo, behind decision gates | [#201](https://github.com/yalicohen12/Mosa/issues/201) |
| 04 | [System architecture](04-system-architecture.md) | scalability, layering, persistence, ops | Reverse DCF is 99% of compute; untyped API has drifted; C→S→R layering; `mosa.db`; CI | [#202](https://github.com/yalicohen12/Mosa/issues/202) |
| 05 | [Design system and UX](05-design-system-and-ux.md) | UI/UX audit (47 screenshots), tokens, IA | Verdict hero; blue/orange valuation semantics; ~12 WCAG failures; mobile results-first | [#203](https://github.com/yalicohen12/Mosa/issues/203) |
| 06 | [Motion and interaction](06-motion-and-interaction-design.md) | Apple fluid-interface principles | Sliders aren't live; springs; sticky verdict bar; MoS gauge; ⌘K; zero new deps | [#204](https://github.com/yalicohen12/Mosa/issues/204) |
| 07 | [Modern web platform](07-modern-web-platform.md) | Chrome modern-web-guidance | 941 kB uncompressed, no cache headers; INP fan-out; code-split ECharts; a11y | [#205](https://github.com/yalicohen12/Mosa/issues/205) |
| 08 | [Valuation engine review](08-valuation-engine-review.md) | quant + code review | P0 margin bug; engines disagree; free terminal growth (RONIC); bridge gaps | [#206](https://github.com/yalicohen12/Mosa/issues/206) |
| 09 | [App bugs and behaviors](09-app-bugs-and-behaviors.md) | API + frontend bug bash | Edits get lost; invalid state; mislabelled errors; type drift | [#207](https://github.com/yalicohen12/Mosa/issues/207) |
| 10 | [Features and capabilities](10-features-and-capabilities.md) | new capabilities | `AssumptionPatch`; SEC frames base rates; MCP server; LLM as explainer only | [#208](https://github.com/yalicohen12/Mosa/issues/208) |
| 11 | [UI/UX refresh](11-ui-ux-refresh.md) | four UI reviews of the shipped app: dashboard, accessibility, mobile/motion/forms, design system | One company shell, one theme per page, one value; 86 findings merged into 50; rubric 69% → ≥ 80% | [#389](https://github.com/yalicohen12/Mosa/issues/389) |
| 12 | [Product surfaces and unified roadmap](12-product-surfaces-and-roadmap.md) | app inventory, sweep of all open items, fUdesIgn skills | Landing page, Home dashboard, settings hub, app bar; ADR 033/034; every open item in one 7-phase roadmap | [#412](https://github.com/yalicohen12/Mosa/issues/412) |

Current UI (fixtures, before any of this work):

| DCF (desktop) | Overview | Mobile DCF |
|---|---|---|
| ![DCF](assets/current-ui/d-light-04-dcf-fold.png) | ![Overview](assets/current-ui/d-light-05-overview-fold.png) | ![Mobile](assets/current-ui/m-light-04-dcf-fold.png) |

| Monte Carlo (dark) | Relative |
|---|---|
| ![MC](assets/current-ui/d-dark-06-mc-fold.png) | ![Relative](assets/current-ui/d-light-07-relative-fold.png) |

## 2. What the ten reviews agree on
1. **Nothing can ship until the data layer is in git** ([#1](https://github.com/yalicohen12/Mosa/issues/1)). The `.gitignore` is fixed in the PR that adds these plans; the collaborator who has `app/data/` must commit it. CI ([#4](https://github.com/yalicohen12/Mosa/issues/4)) is blocked on it.
2. **Numbers must be right and consistent.** Engine bugs ([#6](https://github.com/yalicohen12/Mosa/issues/6), [#81](https://github.com/yalicohen12/Mosa/issues/81), [#82](https://github.com/yalicohen12/Mosa/issues/82), [#83](https://github.com/yalicohen12/Mosa/issues/83)), one canonical value ([#11](https://github.com/yalicohen12/Mosa/issues/11), [#52](https://github.com/yalicohen12/Mosa/issues/52)), the Relative blend using your DCF ([#10](https://github.com/yalicohen12/Mosa/issues/10)), and a backtest of the defaults ([#2](https://github.com/yalicohen12/Mosa/issues/2), [#17](https://github.com/yalicohen12/Mosa/issues/17)).
3. **The live loop is the product.** Coalesce requests instead of a trailing debounce ([#5](https://github.com/yalicohen12/Mosa/issues/5)), skip reverse DCF while dragging ([#62](https://github.com/yalicohen12/Mosa/issues/62)), vectorise reverse DCF ([#38](https://github.com/yalicohen12/Mosa/issues/38)), cut re-render fan-out ([#77](https://github.com/yalicohen12/Mosa/issues/77)), stop dimming results ([#63](https://github.com/yalicohen12/Mosa/issues/63)).
4. **Say the verdict.** A Summary tab with a verdict hero as the default ([#55](https://github.com/yalicohen12/Mosa/issues/55)), contrast-safe semantic colour ([#49](https://github.com/yalicohen12/Mosa/issues/49), [#50](https://github.com/yalicohen12/Mosa/issues/50), [#51](https://github.com/yalicohen12/Mosa/issues/51)), a sticky verdict bar ([#67](https://github.com/yalicohen12/Mosa/issues/67)), a margin-of-safety gauge ([#68](https://github.com/yalicohen12/Mosa/issues/68)).
5. **Don't lose the user's work.** URL-encoded state ([#97](https://github.com/yalicohen12/Mosa/issues/97)), keep edits across refetch ([#92](https://github.com/yalicohen12/Mosa/issues/92)), undoable scenario chips ([#91](https://github.com/yalicohen12/Mosa/issues/91)), undo/redo ([#143](https://github.com/yalicohen12/Mosa/issues/143)); then persistence ([#44](https://github.com/yalicohen12/Mosa/issues/44), [#46](https://github.com/yalicohen12/Mosa/issues/46)).
6. **Be legally shippable.** LICENSE ([#3](https://github.com/yalicohen12/Mosa/issues/3)), data-source attribution ([#18](https://github.com/yalicohen12/Mosa/issues/18)), disclaimer and methodology ([#26](https://github.com/yalicohen12/Mosa/issues/26), [#22](https://github.com/yalicohen12/Mosa/issues/22)).

## 3. Tensions between plans, and how they're resolved
| Tension | Resolution |
|---|---|
| Business (03) wants a hosted Pro tier; Product (01) cuts paid data; Market (02) says yfinance forbids it | **Self-hosted open source first.** Hosted only after the gates in 03 §decision gates: a licensed EOD feed behind `PriceProvider` ([#27](https://github.com/yalicohen12/Mosa/issues/27), [#28](https://github.com/yalicohen12/Mosa/issues/28)), a lawyer review ([#33](https://github.com/yalicohen12/Mosa/issues/33)), and the users ADR ([#14](https://github.com/yalicohen12/Mosa/issues/14)). |
| Heatmap as a draggable 2D pad (06) vs an accessible button table (07) | Ship the accessible table first ([#78](https://github.com/yalicohen12/Mosa/issues/78), [#53](https://github.com/yalicohen12/Mosa/issues/53)); the pad is a progressive enhancement on top ([#145](https://github.com/yalicohen12/Mosa/issues/145)). |
| Verdict Overview (01) vs Summary tab (05) | Same thing: one issue, [#55](https://github.com/yalicohen12/Mosa/issues/55). |
| Mobile bottom sheet (06) vs results-first sticky bar (05, 07) | Results-first with a sticky bar and an assumptions sheet ([#58](https://github.com/yalicohen12/Mosa/issues/58)); container queries ([#155](https://github.com/yalicohen12/Mosa/issues/155)) are the implementation. |
| Motion library vs bundle budget (06, 07) | Zero new runtime deps for P0/P1 (CSS + 60-line spring hook + ECharts transitions). Code-splitting ECharts ([#76](https://github.com/yalicohen12/Mosa/issues/76)) pays for any P2 addition. |
| Plan 05 navigation and theme vs what shipped (a Workspace rail for FCFF, the old tabs for banks, a forced-dark company panel, no ADR) | Plan 11: one company shell with one tab row (ADR 031) and one user-chosen theme per page (ADR 032). Plan 05 carries a status note pointing to plan 11 where they conflict. |
| Every plan proposed its own ADR numbers | One register, below. |
| Agents marked ~25 items P0 | P0 is reserved for six blockers: [#1](https://github.com/yalicohen12/Mosa/issues/1), [#6](https://github.com/yalicohen12/Mosa/issues/6), [#2](https://github.com/yalicohen12/Mosa/issues/2), [#3](https://github.com/yalicohen12/Mosa/issues/3), [#4](https://github.com/yalicohen12/Mosa/issues/4), [#5](https://github.com/yalicohen12/Mosa/issues/5). |
| LLM features (10) vs "math only in Python" (ADR 003) vs cost | LLM is optional, off by default, provider-agnostic, with a monthly budget cap and a numeric-claim guard; it edits assumptions via `AssumptionPatch` and never produces numbers ([#98](https://github.com/yalicohen12/Mosa/issues/98), [#113](https://github.com/yalicohen12/Mosa/issues/113)). |

### ADR register (new decisions to record in `docs/architecture/decisions.md`)
| ADR | Decision | Source | Issue |
|---|---|---|---|
| 012 | Who Mosa is for: public self-hosted tool, one user per install, `user_id` column (decided) | 01 | [#14](https://github.com/yalicohen12/Mosa/issues/14) |
| 013 | Tailwind CSS + shadcn/ui for the web UI (decided) | 05 | |
| 014 | Licence: AGPL-3.0 app, Apache-2.0 engine (decided, pending both owners' sign-off in the PR) | 02, 03 | [#3](https://github.com/yalicohen12/Mosa/issues/3) |
| 015 | AI layer: optional, off by default, provider-neutral, own-model path kept open (decided) | 10 | [#113](https://github.com/yalicohen12/Mosa/issues/113) |
| 016 | Universe from SEC frames, keyed for more markets later (decided) | 01, 10 | [#103](https://github.com/yalicohen12/Mosa/issues/103) |
| 017 | Data-source identity and user-owned data (decided) | 04 | |
| 018 | Persistence: separate `mosa.db`, SQL migration runner | 04 | [#44](https://github.com/yalicohen12/Mosa/issues/44) |
| 019 | Controller → Service → Repository layering | 04 | [#40](https://github.com/yalicohen12/Mosa/issues/40) |
| 020 | API contract: pydantic is the source of truth; generated TS + zod | 04 | [#41](https://github.com/yalicohen12/Mosa/issues/41) |
| 021 | Single worker while state is in-process | 04 | [#136](https://github.com/yalicohen12/Mosa/issues/136) |
| 022 | Upstream etiquette: EDGAR ≤ 8 rps, submissions-first | 04 | [#47](https://github.com/yalicohen12/Mosa/issues/47) |
| 031 | Company navigation: one shell for every valuation model, one horizontal tab row, one route set shared with ⌘K, shortcuts and titles (decided) | 11 | [#363](https://github.com/yalicohen12/Mosa/issues/363) |
| 032 | Theming: one user-chosen theme per page (System/Light/Dark), no forced regional themes, density as a mode, generated OKLCH roles behind the shadcn names (decided) | 11 | [#360](https://github.com/yalicohen12/Mosa/issues/360), [#372](https://github.com/yalicohen12/Mosa/issues/372), [#49](https://github.com/yalicohen12/Mosa/issues/49) |

## 4. Unified roadmap

```mermaid
flowchart LR
  P0[0 Unblock] --> P1[1 Trust]
  P0 --> P4[4 Reach]
  P1 --> P2[2 Verdict + design system]
  P1 --> P3[3 Memory]
  P2 --> P4
  P3 --> P5[5 Depth]
  P4 --> P6[6 Hosted - gated]
  P5 --> P6
```

### Phase 0 — Unblock (days)
Get the repo whole and checkable.
- Data layer in git [#1](https://github.com/yalicohen12/Mosa/issues/1) · CI [#4](https://github.com/yalicohen12/Mosa/issues/4) · uv lockfile and pinned Python [#34](https://github.com/yalicohen12/Mosa/issues/34) · localhost bind by default [#35](https://github.com/yalicohen12/Mosa/issues/35)
- LICENSE [#3](https://github.com/yalicohen12/Mosa/issues/3) · attribution [#18](https://github.com/yalicohen12/Mosa/issues/18) · disclaimer [#26](https://github.com/yalicohen12/Mosa/issues/26)
- Production serving: SPA fallback and Docker [#48](https://github.com/yalicohen12/Mosa/issues/48), cache headers [#74](https://github.com/yalicohen12/Mosa/issues/74), compression [#75](https://github.com/yalicohen12/Mosa/issues/75)

### Phase 1 — Trust (2–4 weeks)
Correct, consistent numbers, and a slider loop that is actually live.
- Engine: [#6](https://github.com/yalicohen12/Mosa/issues/6) [#81](https://github.com/yalicohen12/Mosa/issues/81) [#82](https://github.com/yalicohen12/Mosa/issues/82) [#83](https://github.com/yalicohen12/Mosa/issues/83) [#156](https://github.com/yalicohen12/Mosa/issues/156) · property tests [#86](https://github.com/yalicohen12/Mosa/issues/86) · ROIC-consistent terminal [#84](https://github.com/yalicohen12/Mosa/issues/84) · full bridge [#85](https://github.com/yalicohen12/Mosa/issues/85)
- Defaults: backtest [#2](https://github.com/yalicohen12/Mosa/issues/2) → rework [#17](https://github.com/yalicohen12/Mosa/issues/17) · calibration of P(value > price) [#25](https://github.com/yalicohen12/Mosa/issues/25) · Damodaran tables [#8](https://github.com/yalicohen12/Mosa/issues/8) · D&A fix [#7](https://github.com/yalicohen12/Mosa/issues/7)
- Live loop: [#5](https://github.com/yalicohen12/Mosa/issues/5) [#62](https://github.com/yalicohen12/Mosa/issues/62) [#38](https://github.com/yalicohen12/Mosa/issues/38) [#77](https://github.com/yalicohen12/Mosa/issues/77) [#63](https://github.com/yalicohen12/Mosa/issues/63)
- State integrity: [#90](https://github.com/yalicohen12/Mosa/issues/90) [#91](https://github.com/yalicohen12/Mosa/issues/91) [#92](https://github.com/yalicohen12/Mosa/issues/92) [#94](https://github.com/yalicohen12/Mosa/issues/94) [#95](https://github.com/yalicohen12/Mosa/issues/95) [#96](https://github.com/yalicohen12/Mosa/issues/96)
- Contract: typed responses and generated TS [#41](https://github.com/yalicohen12/Mosa/issues/41) · terminal column bug [#37](https://github.com/yalicohen12/Mosa/issues/37) · caches [#42](https://github.com/yalicohen12/Mosa/issues/42)

### Phase 2 — Verdict and design system (3–5 weeks)
- Tokens and semantics [#49](https://github.com/yalicohen12/Mosa/issues/49) [#50](https://github.com/yalicohen12/Mosa/issues/50) [#51](https://github.com/yalicohen12/Mosa/issues/51) [#52](https://github.com/yalicohen12/Mosa/issues/52) · canonical value [#11](https://github.com/yalicohen12/Mosa/issues/11) · Relative uses your DCF [#10](https://github.com/yalicohen12/Mosa/issues/10)
- Summary tab / verdict hero [#55](https://github.com/yalicohen12/Mosa/issues/55) · sticky verdict bar [#67](https://github.com/yalicohen12/Mosa/issues/67) · MoS gauge [#68](https://github.com/yalicohen12/Mosa/issues/68) · spring numbers [#64](https://github.com/yalicohen12/Mosa/issues/64) · number typography [#65](https://github.com/yalicohen12/Mosa/issues/65)
- DCF workspace on key drivers [#57](https://github.com/yalicohen12/Mosa/issues/57) · glossary and `<Term>` explainers [#56](https://github.com/yalicohen12/Mosa/issues/56) [#54](https://github.com/yalicohen12/Mosa/issues/54) · methodology page [#22](https://github.com/yalicohen12/Mosa/issues/22)
- Accessibility: [#78](https://github.com/yalicohen12/Mosa/issues/78) [#79](https://github.com/yalicohen12/Mosa/issues/79) [#80](https://github.com/yalicohen12/Mosa/issues/80) [#59](https://github.com/yalicohen12/Mosa/issues/59) [#152](https://github.com/yalicohen12/Mosa/issues/152) [#66](https://github.com/yalicohen12/Mosa/issues/66) · charts with table views [#60](https://github.com/yalicohen12/Mosa/issues/60)
- Mobile results-first [#58](https://github.com/yalicohen12/Mosa/issues/58) · code-split [#76](https://github.com/yalicohen12/Mosa/issues/76)

### Phase 2b — UI/UX refresh (plan 11, now)
The four UI reviews of the shipped app (2026-11-21) found the verdict and design-system work shipped, then forked: two company shells, a forced-dark panel, five "values" for one stock. Plan 11 orders the fix in four sub-phases; tracking [#389](https://github.com/yalicohen12/Mosa/issues/389).
- **A, blockers and trust:** view-link overlap [#358](https://github.com/yalicohen12/Mosa/issues/358) · chart colours from the container [#359](https://github.com/yalicohen12/Mosa/issues/359) · theme plumbing [#49](https://github.com/yalicohen12/Mosa/issues/49) [#191](https://github.com/yalicohen12/Mosa/issues/191) · remove the forced panel [#360](https://github.com/yalicohen12/Mosa/issues/360) · notice off focus [#361](https://github.com/yalicohen12/Mosa/issues/361) · one value [#362](https://github.com/yalicohen12/Mosa/issues/362) · one company shell [#363](https://github.com/yalicohen12/Mosa/issues/363) · verdict gauge for every company [#68](https://github.com/yalicohen12/Mosa/issues/68) · premium wording [#365](https://github.com/yalicohen12/Mosa/issues/365) · busy buttons [#366](https://github.com/yalicohen12/Mosa/issues/366) · focus rings [#367](https://github.com/yalicohen12/Mosa/issues/367) · axe and gate in CI [#373](https://github.com/yalicohen12/Mosa/issues/373)
- **B, structure and IA:** say it once [#364](https://github.com/yalicohen12/Mosa/issues/364) · freshness [#141](https://github.com/yalicohen12/Mosa/issues/141) · docked assumptions [#369](https://github.com/yalicohen12/Mosa/issues/369) · home as a review inbox [#380](https://github.com/yalicohen12/Mosa/issues/380) · ticker hovercards [#381](https://github.com/yalicohen12/Mosa/issues/381) · Relative [#138](https://github.com/yalicohen12/Mosa/issues/138) · Odds [#137](https://github.com/yalicohen12/Mosa/issues/137) · token alias layer [#372](https://github.com/yalicohen12/Mosa/issues/372) · colour roles [#383](https://github.com/yalicohen12/Mosa/issues/383) · type scale [#151](https://github.com/yalicohen12/Mosa/issues/151)
- **C, mobile and forms:** phone layout [#58](https://github.com/yalicohen12/Mosa/issues/58) · bottom tab bar [#379](https://github.com/yalicohen12/Mosa/issues/379) · 16 px inputs [#370](https://github.com/yalicohen12/Mosa/issues/370) · targets [#59](https://github.com/yalicohen12/Mosa/issues/59) · NumberField [#153](https://github.com/yalicohen12/Mosa/issues/153) · form labels and errors [#371](https://github.com/yalicohen12/Mosa/issues/371) · peer editor [#368](https://github.com/yalicohen12/Mosa/issues/368) · tables [#378](https://github.com/yalicohen12/Mosa/issues/378)
- **D, polish and motion (can overlap Phase 4–5):** reduced motion [#384](https://github.com/yalicohen12/Mosa/issues/384) · number tweens [#64](https://github.com/yalicohen12/Mosa/issues/64) · view transitions [#192](https://github.com/yalicohen12/Mosa/issues/192) · sheet motion [#388](https://github.com/yalicohen12/Mosa/issues/388) · drift check [#387](https://github.com/yalicohen12/Mosa/issues/387)
- Done when: dashboard rubric ≥ 80% with no must-check at 0, the gate at zero on the core routes, axe clean, mobile and forms rubrics ≥ 80% (plan 11 §7).

### Phase 3 — Memory (3–6 weeks)
- URL state [#97](https://github.com/yalicohen12/Mosa/issues/97) · undo/redo [#143](https://github.com/yalicohen12/Mosa/issues/143) · changed-fields summary [#174](https://github.com/yalicohen12/Mosa/issues/174)
- Users ADR [#14](https://github.com/yalicohen12/Mosa/issues/14) → `mosa.db` [#44](https://github.com/yalicohen12/Mosa/issues/44) → scenarios, snapshots, watchlists [#46](https://github.com/yalicohen12/Mosa/issues/46) → versions on saved rows [#45](https://github.com/yalicohen12/Mosa/issues/45)
- Freshness strip and refresh [#13](https://github.com/yalicohen12/Mosa/issues/13) · "why did it move" [#15](https://github.com/yalicohen12/Mosa/issues/15) · watchlist [#16](https://github.com/yalicohen12/Mosa/issues/16) · nightly jobs [#132](https://github.com/yalicohen12/Mosa/issues/132) · thesis checks [#124](https://github.com/yalicohen12/Mosa/issues/124)
- `AssumptionPatch` [#98](https://github.com/yalicohen12/Mosa/issues/98) · `.mosa.json` files [#23](https://github.com/yalicohen12/Mosa/issues/23)

### Phase 4 — Reach (2–4 weeks, can overlap 2–3)
- README positioning [#19](https://github.com/yalicohen12/Mosa/issues/19) · Docker image on GHCR [#21](https://github.com/yalicohen12/Mosa/issues/21) · fixtures demo on GitHub Pages [#20](https://github.com/yalicohen12/Mosa/issues/20)
- MCP server [#110](https://github.com/yalicohen12/Mosa/issues/110) · CLI [#111](https://github.com/yalicohen12/Mosa/issues/111) · `mosa-engine` on PyPI [#125](https://github.com/yalicohen12/Mosa/issues/125)
- Shareable card [#24](https://github.com/yalicohen12/Mosa/issues/24) · launch: Show HN, r/ValueInvesting, r/selfhosted [#32](https://github.com/yalicohen12/Mosa/issues/32)
- Benchmark against Alpha Spread, Morningstar and GuruFocus [#127](https://github.com/yalicohen12/Mosa/issues/127)

### Phase 5 — Depth (ongoing)
- Statements tab [#106](https://github.com/yalicohen12/Mosa/issues/106) · quality scores [#105](https://github.com/yalicohen12/Mosa/issues/105) · provenance tree [#107](https://github.com/yalicohen12/Mosa/issues/107) · ROIC tree [#118](https://github.com/yalicohen12/Mosa/issues/118)
- SEC frames universe [#103](https://github.com/yalicohen12/Mosa/issues/103) → base rates on sliders [#104](https://github.com/yalicohen12/Mosa/issues/104) · 8-K red flags and restatements [#102](https://github.com/yalicohen12/Mosa/issues/102)
- Decision support: "what would change my mind" [#99](https://github.com/yalicohen12/Mosa/issues/99) · Kelly sizing [#100](https://github.com/yalicohen12/Mosa/issues/100) · MoS policy [#112](https://github.com/yalicohen12/Mosa/issues/112) · decision journal [#116](https://github.com/yalicohen12/Mosa/issues/116)
- Engine depth: EPV [#87](https://github.com/yalicohen12/Mosa/issues/87) · editable scenario weights [#88](https://github.com/yalicohen12/Mosa/issues/88) · MC calibration [#89](https://github.com/yalicohen12/Mosa/issues/89)
- Financials (residual income) [#9](https://github.com/yalicohen12/Mosa/issues/9) · LLM layer [#113](https://github.com/yalicohen12/Mosa/issues/113) → NL scenarios [#114](https://github.com/yalicohen12/Mosa/issues/114) · challenger [#115](https://github.com/yalicohen12/Mosa/issues/115)

### Phase 6 — Hosted (gated, not before the gates in plan 03)
- PriceProvider and licence quotes [#27](https://github.com/yalicohen12/Mosa/issues/27) [#28](https://github.com/yalicohen12/Mosa/issues/28) · lawyer review [#33](https://github.com/yalicohen12/Mosa/issues/33) · multi-user safety [#29](https://github.com/yalicohen12/Mosa/issues/29) · auth modes [#135](https://github.com/yalicohen12/Mosa/issues/135)
- Share pages with OG images [#30](https://github.com/yalicohen12/Mosa/issues/30) · embeds [#128](https://github.com/yalicohen12/Mosa/issues/128) · accounts and billing [#129](https://github.com/yalicohen12/Mosa/issues/129) · analytics [#31](https://github.com/yalicohen12/Mosa/issues/31)

## 5. Metrics
- **North star:** theses kept current, i.e. saved valuations re-checked within 30 days of a new 10-K/10-Q for that ticker (plan 01).
- **Guardrails:**
  - Cold time to first value under 60 s.
  - Slider-to-value p95 at most 200 ms locally.
  - Bundle on the Search route at most 250 kB gzip.
  - Default bias from the backtest: median value/price between 0.8 and 1.25.
- **Reach (Phase 4):** GitHub stars, Docker pulls, MCP installs, demo visits, `.mosa.json` files shared.
- **Business (Phase 6 gates):** 03 §gates. Gate A is traction; Gate B is $500 MRR; Gate C is $3k MRR.

## 6. Decisions the owners need to make
Decided 2026-11-21 and recorded in `docs/architecture/decisions.md`:
1. **Licence**: AGPL-3.0 for the app, Apache-2.0 for `app/engine/` (ADR 014, [#3](https://github.com/yalicohen12/Mosa/issues/3)); needs both copyright holders' approval in its PR.
2. **Who Mosa is for**: public open-source self-hosted tool, one user per install, built so a hosted product stays possible (ADR 012, [#14](https://github.com/yalicohen12/Mosa/issues/14)).
3. **Phase 5 financials**: built ([#9](https://github.com/yalicohen12/Mosa/issues/9)).
4. **AI features**: later, optional and provider-neutral, keeping a path to our own trained model (ADR 015, [#113](https://github.com/yalicohen12/Mosa/issues/113)).
5. **Screener universe**: SEC frames, keyed by market so other countries can be added (ADR 016, [#103](https://github.com/yalicohen12/Mosa/issues/103)).
6. **Data identity and user data**: SEC identity is install config; per-user keys and user-owned data go through one credentials layer, aggregate use only with opt-in (ADR 017).
7. **Navigation model**: one company shell for every valuation model, one horizontal tab row (a bottom bar on phones), one route set shared with ⌘K; the Workspace rail and the residual-income tab row both go (ADR 031, [#363](https://github.com/yalicohen12/Mosa/issues/363)).
8. **Theming**: the page follows one user-chosen theme (System/Light/Dark); no region forces its own; the dense "instrument" feel returns as a density mode; colours come from the generated OKLCH roles behind the shadcn names (ADR 032, [#360](https://github.com/yalicohen12/Mosa/issues/360), [#372](https://github.com/yalicohen12/Mosa/issues/372)).
