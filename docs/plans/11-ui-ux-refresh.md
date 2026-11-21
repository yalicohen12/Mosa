# 11 – UI/UX refresh: one shell, one theme, one value

> **Tracking issue:** [#389](https://github.com/yalicohen12/Mosa/issues/389) lists every GitHub issue from this plan by phase. Overall sequencing: [00-master-plan.md](00-master-plan.md).

Status: plan, 2026-11-21. Source: four UI reviews of the production build of `dev` @ 19567c3 at 1440 and 390 px, light and dark:
- product and dashboard UX;
- accessibility (WCAG 2.2 AA);
- mobile, motion and forms;
- design system and visual style.

They used the fUdesIgn skills (`dashboard-ui`, `design-review`, `accessibility`, `mobile-ui`, `motion-ui`, `forms-ui`, `design-system`), a rendered design gate over 11 routes and a UI lint of `web/src`. This page merges their 86 findings into 50, records two decisions (ADR 031 navigation, ADR 032 theming), and orders the work. **Work is tracked in issues, not here.**

## TL;DR
1. **The engine and the explainability are strong; the interface spends the trust they earn.** Mosa already shows more method than Alpha Spread or Simply Wall St (provenance, base rates, reverse DCF in words, a calibrated journal). But the company page looks like two apps, one stock shows five "values", and in the light theme the range charts are unreadable.
2. **Three root causes explain most of the 853 gate findings:**
   - The forced-dark `.co-panel` plus `useChartTheme()` reading `:root` tokens (`theme.ts:15`). Together they produce the mixed theme (11), the invisible canvas ink (28), the contrast failures (16) and the unlabelled football field.
   - `min-w-0` at `Workspace.tsx:145`, which causes all 20 text overlaps.
   - The Workspace redesign (`eca5007`, `b5ac2ac`, `9eb2acb`), which shipped with no ADR. It left banks on the old shell and dropped the gauge (#68), the ≈ estimate (#69), the phone layout (#58) and URL state (#79/#97) for every FCFF company.
3. **Decisions:**
   - **One company shell** with one horizontal tab row and one route contract, shared with ⌘K (ADR 031).
   - **One theme per page**, chosen by the user (System/Light/Dark), with no region forcing its own (ADR 032).
   - The colour source moves to the generated OKLCH roles behind the existing shadcn names (an alias layer, so no component renames).
4. **Order:**
   - **Phase A:** blockers and trust. These are six P0s, each S or M.
   - **Phase B:** structure and IA.
   - **Phase C:** mobile and forms.
   - **Phase D:** polish and motion.
5. **Done means:**
   - dashboard rubric ≥ 80% with no must-check at 0;
   - the gate at zero on the core routes;
   - axe clean;
   - mobile and forms rubrics ≥ 80%.

   CI enforces it ([#373](https://github.com/yalicohen12/Mosa/issues/373)).

---

## 1. Design brief

The four questions from `design-system` step 2, grounded in plan 01 §2 (personas P1–P3, JTBD-1…5), `PRODUCT.md` and `DESIGN.md`.

**1. Why would someone open it?**
- **Decide (P1 JTBD-1, P2 JTBD-4).** "At today's price, is there a margin of safety in TICKER, and how wrong can I be?" The arrival question is a verdict plus a confidence: Undervalued, Fair or Overvalued, with a range and odds.
- **Review (JTBD-2).** "A 10-Q landed, or I haven't looked in a while. Does my thesis still hold, and what moved my value?" This arrival starts on **home**, not on a company.

**2. How do they actually use it?**
- **P1, the owner-analyst** (10–30 names), works at a desk in 10–40 minute sessions. They start from defaults, push 2–4 drivers and save a snapshot or a thesis.
- **P2, a tip-check**, takes under 5 minutes, often on a phone, and never touches a slider.
- Use is periodic and filing-driven, about four times a year per name. It is not real-time.
- One user per install (ADR 012).

**3. What would they want to know next?**
- From the verdict:
  - "Why this value?" (drivers, provenance, reverse DCF).
  - "What would have to be true at this price?" (implied growth against history and base rates).
  - "How sure?" (MC odds, sensitivity).
- Then "compared to what?" (peers and own history), with each peer one hover from its own verdict.
- From home: "which of my names changed, and which theses are due?"

**4. What are you willing to leave out?**
- Real-time quotes, intraday colour and alerts.
- Portfolio aggregation.
- A screener until calibration.
- LLM features (ADR 015).
- Any buy/sell wording.
- A 30-panel "everything" page.
- Repetition: on the Valuation view, one value, one price and one verdict, each shown once.

Accepted trade-off: P1 loses a little first-screen density (the forecast and bridge move one click down) so P2 gets a 5-second answer.

**Profile:**
- Domain: investing research and valuation; dashboard type **analytical** (company) and **strategic** (home).
- Density medium; theme **System**; motion low.
- Verdict scale neutral (blue/orange, never success/danger).
- Must-have states: low confidence, not computable, assumptions changed.

## 2. Scores per lens

| Lens (rubric) | Score | Band | Must-checks at 0 |
|---|---|---|---|
| Dashboard (`dashboard-ui` `ref-design-review-rubric.md`, 39 checks, 6 page types) | **69%** mean | redesign | Relative A1, D1; Financials A1 |
| Accessibility (`accessibility` `aref-audit-rubric-and-report.md`) | **39/64 = 61%** | ship: no | K4 focus not obscured, C1 text contrast, T1 automated run clean |
| Mobile (`mobile-ui` `moref-mobile-review-rubric.md`, 24 applicable) | **25/48 = 52%** | redesign | A1 targets, D1 input type size, D2 200% text |
| Forms (`forms-ui` `fref-form-review-rubric.md`, 22 applicable) | **20/44 = 45%** | redesign | I1, I2, V2, V3, S1, S5, X2 |
| Motion (`motion-ui` `mref-motion-review-rubric.md`, 12 applicable) | **22/24 = 92%** | ship | none: what exists is well built; the gaps are **missing** motion (no tween on discrete changes, no view transitions, no sheet enter/exit, a global reduced-motion kill switch) |

Dashboard rubric per page type:

| Home | Valuation | Monte Carlo | Relative | Financials | Quality |
|---|---|---|---|---|---|
| 79% | 59% | 73% | 61% | 67% | 80% |

Most points are lost on H1 (one shell), D7 (one theme), D6 (no decoration on data), H2/H3 (390 px, touch), G1 (URL state), E2/E3 (precision).

**Rendered gate** (11 routes × light/dark × 1440/390): **853 findings, FAIL.**

| Detector | Count | Triage |
|---|---:|---|
| `DR-TARGET-SIZE` | 678 | 4 real AA failures (MC `?` HowLink); 292 touch-rule (44 px) shortfalls at 390; the rest pass by the spacing exception or are containers or native ranges |
| `DR-MEDIA-ALT` | 100 | all false positives: every canvas sits inside a named `role="img"` wrapper |
| `DR-CANVAS-INK` | 28 | real: charts take root (light) ink onto the dark company card |
| `DR-TEXT-OVERLAP` | 20 | real: one bug, `Workspace.tsx:145` `min-w-0` |
| `DR-CONTRAST` | 16 | real: inline chart colours on the dark card (`Relative.tsx:318`) |
| `DR-MIXED-THEME` | 11 | real: `.co-panel` forced dark on every company route |
| Focus visible, reduced motion, overflow, clipped, truncation, tabular nums | 0 | pass |

**UI lint** (43):
- `LU-DISABLED-BUSY` 25: all real for the busy term.
- `LU-TOFIXED-MONEY` 6.
- `LU-OUTLINE-NONE` 5: 1 real (`CommandInput`), 4 containers.
- `LU-RAW-HEX` 4.
- `LU-BACKDROP-NO-FALLBACK` 3.

**axe-core 4.10.2** (wcag22aa, 11 routes × 2 themes):
- `target-size` (1 real);
- `aria-valid-attr-value` (critical, home combobox);
- `scrollable-region-focusable` (MC);
- `empty-table-header` (DCF);
- `landmark-one-main`, `region` and `heading-order` (settings, journal).

`color-contrast` came back incomplete on the company routes (gradient backgrounds), so the gate measured that instead.

## 3. Target information architecture

### 3.1 Routes and navigation (one shell for every company, ADR 031)

```
/                         Home: review inbox + watchlist + search          (strategic rhythm, list container)
/c/:t                     -> /c/:t/summary
/c/:t/summary             Verdict + why (drivers, implied story) + price vs value + odds teaser
/c/:t/value               The workbench: bridge, forecast, reverse table, sensitivity; assumptions docked
/c/:t/odds                Monte Carlo story + tornado + stress tests        (was "Monte Carlo" + "Risk and odds")
/c/:t/peers               Football field + multiples table (in-cell bullets) (was "Relative")
/c/:t/financials          Statements + trend charts
/c/:t/quality             Scores (FCFF; banks show bank checks or omit the tab, labelled)
/c/:t/notes               Snapshots, saved scenarios, journal, valuation file (was the "My notes" sub-tab)
/journal  /methodology  /glossary  /settings   in a slim top bar, not only the footer
```

- **One horizontal tab row** under a sticky verdict header, identical for FCFF and residual-income companies. Only the content of `value` differs. The left rail and the in-page sub-tabs go away, so there are at most two levels (tab → sheet).
- **One `VIEWS` array** drives the tab row, ⌘K "Go to", the `1–7` shortcuts and `document.title`.
- Views are titled by their question (Value, Odds, Peers). Panel titles are in sentence case, with no tracked all-caps eyebrows.
- **Assumptions are global to the company.** They are docked beside the results on `value` at ≥ 1280 px, a side sheet from 640 to 1279 px, and a bottom sheet with detents below 640 px. Any "Edit" link on a driver opens the panel and focuses that field.
- **Every ticker** anywhere is a `CompanyLink` with a context hovercard.
- **Phone (< 640 px):** a bottom tab bar (five slots plus "More") with the docked result bar above it. Together they stay ≤ 15% of the viewport once the notice is gone.

Issues: [#363](https://github.com/yalicohen12/Mosa/issues/363), [#358](https://github.com/yalicohen12/Mosa/issues/358), [#369](https://github.com/yalicohen12/Mosa/issues/369), [#379](https://github.com/yalicohen12/Mosa/issues/379), [#381](https://github.com/yalicohen12/Mosa/issues/381), [#58](https://github.com/yalicohen12/Mosa/issues/58).

### 3.2 Home (desktop 1440)

```
┌ Mosa ── [ Search ticker or company…                    ⌘K ] ─────────── Journal  Methodology  Settings  ◐ ┐
├─────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Since you last looked (Nov 14)                                                     Theses kept current 7/10 │
│  ● MSFT  new 10-Q filed Nov 3 · value $459 → $471 (+2.6%) · still Fair             [Review →]               │
│  ● AAPL  verdict changed: Fair → Overvalued on Nov 18 (price +9%)                   [Review →]               │
│  ○ 2 theses due for review this month                                               [Open journal →]        │
├─────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Watchlist (3)                                         Sort [Price premium ▾]   Filter [All | Filed since ▾] │
│ Company            Verdict        Range (bear–bull) vs price            Value   Price   Δ since snapshot    │
│ AAPL Apple         ▲ Overvalued   ├──■──┤················│ $343         $186    $343    — no snapshot      │
│ JPM  JPMorgan      ● Fair         ├────■──│──┤                          $274    $311    +2% · 10-Q new     │
│ MSFT Microsoft     ● Fair         ├──────■│───┤                         $459    $485    −1%                 │
│   (row = link; hover/focus ticker = preview card; mobile: rows become 2-line cards)                         │
├─────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Recent  [KO ● Fair] [NVDA ▲ Overvalued] [COST ▲ Overvalued]        First visit only: Try AAPL · KO · COST… │
│ How Mosa works: ① SEC filings + prices → ② your assumptions, three scenarios → ③ a value range and the odds │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
footer: Not investment advice · sources · keyboard
```

Issues: [#380](https://github.com/yalicohen12/Mosa/issues/380), [#189](https://github.com/yalicohen12/Mosa/issues/189), [#139](https://github.com/yalicohen12/Mosa/issues/139), [#362](https://github.com/yalicohen12/Mosa/issues/362).

### 3.3 Company › Summary (desktop 1440)

```
┌ ← Mosa   AAPL Apple Inc. · Technology        [Search ⌘K]                         ☆ Watching   ⤴ Share     ┐
│ 10-Q Q3 FY26 filed Nov 3 · price Nov 20 (delayed) · ⚠ 1 data note                         ↻ Refresh        │
├──────────────────────────────── sticky, condenses to one line on scroll ────────────────────────────────────┤
│  Mosa value  $186        ▲ Overvalued          Price $343 · 84% above value · no margin of safety         │
│  ├─ bear $129 ──── [▒▒ fair zone $149–$223 ▒▒] ── bull $253 ┤··························│ price $343        │
│  Medium confidence · TV 56% of EV · 0 critical notes · How we judge this →                                 │
│  [Bear] [Base●] [Bull]  Custom (2 changes) ↺                                         [Edit assumptions]    │
├─────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ [Summary] [Value] [Odds] [Peers] [Financials] [Quality] [Notes]                                            │
├─────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
│ What the price assumes                                  │ Price vs Mosa value, 5y (filing ◆ snapshot ● marks)│
│  Year-1 revenue growth 25.5%  vs 3y actual 7.7%,        │  $400 ┤                         ╱╲╱ price          │
│   higher than 99% of similar company-years ▮▮▮▮▮▮│      │  $200 ┤ ▒▒▒▒▒ bear–bull band ▒▒▒▒── value $186    │
│  Or a 7.3% cost of capital vs 9.5% computed             │     0 └──────────────────────────────────          │
│  No margin or terminal growth alone closes the gap      │  View as table                                      │
├─────────────────────────────────────────────────────────┴───────────────────────────────────────────────────┤
│ What drives $186   Growth Y1 9.3% (Edit) · Target EBIT margin 31.9% (Edit) · WACC 9.5% (Edit)              │
│ Odds (Monte Carlo)  8% of 10,000 simulations above price · price at 92nd percentile   Open Odds →         │
│ Peers               P/E 38.2× vs peer median 24.7× (MSFT ⓘ, NVDA ⓘ …)                Open Peers →         │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Value** is the docked workbench: `[results: bridge · forecast · reverse table · sensitivity] | [assumptions 360px, diff summary on top]`.
- **Phone (390):**
  - The verdict header condenses to `AAPL $186 ▲ Overvalued · 84% above`.
  - The bottom tab bar and the docked result bar sit at the bottom.
  - Assumptions open in a bottom sheet with a medium detent, so the value and the chart stay visible while you drag.
  - Summary stacks in this order: verdict, what the price assumes, chart, drivers.

Issues: [#68](https://github.com/yalicohen12/Mosa/issues/68), [#364](https://github.com/yalicohen12/Mosa/issues/364), [#365](https://github.com/yalicohen12/Mosa/issues/365), [#141](https://github.com/yalicohen12/Mosa/issues/141), [#102](https://github.com/yalicohen12/Mosa/issues/102).

## 4. Design-system decision

**Theme (ADR 032):**
- Every page follows **one** theme, the user's choice of System, Light or Dark, persisted and applied before paint with no flash.
- No region forces its own theme. The forced-dark `.co-panel` "instrument panel" (`index.css:110-129`, chosen in `eca5007` with no ADR) is removed ([#360](https://github.com/yalicohen12/Mosa/issues/360)).
- Its dense feel comes back on purpose as a **density mode** (`data-density="compact"` on the forecast, financials and peers tables), not as a colour theme.
- If the owner wants the dark look, it is the user's Dark theme plus compact density.
- Charts resolve colours from their container through one theme store ([#359](https://github.com/yalicohen12/Mosa/issues/359)).

**Token source.** The generator (`design-system` `scripts/theme.mjs`, finance profile) produced a verified OKLCH set. Inputs: hue 95, tint 0.6, accent `#0f6b5c`, contrast 60, comfortable density, radius 8.
- 300 pairs pass WCAG 2 and APCA; 0 failures.
- Dark muted text rises from Lc 47 to Lc 63.
- Mosa's own roles sit in `mosa-roles.css`, checked by `verify-mosa-roles.mjs` (WCAG + APCA + CVD separation):
  - valuation: `--val-under` / `--val-fair` / `--val-over`;
  - a 7-step lightness-ordered heat ramp;
  - CVD-checked chart series (price ink, value accent, scenario muted and dashed, peers violet, history grey-violet);
  - six type roles (`meta 12 · body 14 · heading 14/600 · title 18 · kpi 24 · hero 32`).

The proposal files are in [`assets/design-system-v2/`](assets/design-system-v2/). They are not wired into the app; implementation goes through the issues below.

| File | What it is |
|---|---|
| `DESIGN.md` | Draft v2.0.0 decision record: brief, principles, tokens and why, chart rules, motion budget, density, theming, page overrides, deviations |
| `theme.json` | Generator inputs |
| `tokens/tokens.css` | Generated roles: light, dark, `[data-theme]`, high contrast, density, money conventions |
| `tokens/tokens.json`, `tokens/design-md-frontmatter.md` | DTCG tokens and DESIGN.md front matter |
| `tokens/theme-report.json` | Verification report (300 pairs, 9 lightness adjustments, 11 gamut-mapped) |
| `tokens/tailwind.css`, `tokens/shadcn.css` | Generated mappings, **not to be loaded** (see below) |
| `mosa-roles.css` | The alias layer: shadcn names → roles, plus valuation, heat, series and type roles and `@theme inline` |
| `scripts/verify-mosa-roles.mjs` (+ `.out`), `scripts/search-series.mjs` | Domain-role verifier and the series-colour search |

**Alias-layer migration.** About 530 utility uses (`text-muted-foreground` 136, `border-border` 67, …) keep their names; the alias layer re-points them.
- Do **not** load the generated `shadcn.css`: its `--accent` is shadcn's hover tint and collides with the role `--accent`. The alias maps `bg-accent` to `--surface-2` instead.
- Do **not** load the generated `tailwind.css`: it removes Tailwind's palette and renames utilities.

The steps, each a small PR to `dev` with a gate run in both themes before the next:

| Step | Change | Issue | Gate |
|---|---|---|---|
| 1 | Add the files under `web/design/`; CI regenerates and diffs; the verifier runs. Nothing imports them | [#372](https://github.com/yalicohen12/Mosa/issues/372), [#152](https://github.com/yalicohen12/Mosa/issues/152) | no visual change |
| 2 | Theme plumbing: `color-scheme` meta, `<head>` script sets `data-theme`, `[data-theme]` blocks | [#49](https://github.com/yalicohen12/Mosa/issues/49), [#191](https://github.com/yalicohen12/Mosa/issues/191) | no change on System |
| 3 | Chart theme store resolving inside the container; drop the inline colour at `Relative.tsx:318` | [#359](https://github.com/yalicohen12/Mosa/issues/359) | `DR-CONTRAST` → 0 |
| 4 | Remove the forced panel (the one visible change; ships alone) | [#360](https://github.com/yalicohen12/Mosa/issues/360) | `DR-MIXED-THEME`, `DR-CANVAS-INK` → 0 |
| 5 | Swap the token source behind the same names; replace the live `DESIGN.md` with v2 | [#372](https://github.com/yalicohen12/Mosa/issues/372) | contrast test incl. APCA; small tone diff only |
| 6 | Theme toggle UI in Settings | [#49](https://github.com/yalicohen12/Mosa/issues/49) | |
| 7 | Type scale: root 100%, codemod 17 arbitrary sizes onto 6 roles | [#151](https://github.com/yalicohen12/Mosa/issues/151) | `DR-TEXT-OVERLAP` must not rise at 200% |
| 8 | Semantics: `--val-fair`, neutral scenario chips, direction ≠ valuation, series, heat ramp with legend | [#383](https://github.com/yalicohen12/Mosa/issues/383) | |
| 9 | Radius, shadow, padding tokens | [#387](https://github.com/yalicohen12/Mosa/issues/387) | |
| 10 | Drift check in CI; remove deprecated aliases in tokens 3.0.0 | [#387](https://github.com/yalicohen12/Mosa/issues/387) | |

Rollback: every step except 4 keeps all class names and reverts on its own. Step 4 stands alone.

**Navigation (ADR 031):** one company shell for every valuation model, one horizontal tab row, one route set (§3.1) and one `VIEWS` array shared by the tab row, ⌘K, shortcuts and titles. On phones it becomes a bottom bar. This replaces both the Workspace rail with its sub-tabs and the residual-income tab row.

## 5. Findings (deduplicated)

86 review findings (product PD-01…22, accessibility A11Y-01…19, mobile MOB-1…14, motion MOT-1…8, forms FRM-1…8, design system DS-01…15) plus the gate and lint merge into **50**. They are grouped into workstreams and ordered by impact on the goal: *a user knows what a stock is worth and how wrong they could be, quickly and with trust.* Severity is the highest of the merged findings.

### WS1 Trust: theme and legibility
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-01 | Forced-dark `.co-panel` makes every company route a mixed-theme page: cyan second accent, card gradient, 2 px `!important` radius, monospace costume. Sheets leak light on dark; browser chrome mismatches | PD-02, DS-01, DS-04, DS-05, DS-07, PD-17, MOB-5, MOB-13; gate MIXED-THEME 11 | blocker | [#360](https://github.com/yalicohen12/Mosa/issues/360) |
| U-02 | Charts and inline colours read `:root` tokens, so light ink lands on the dark card. Football-field labels are invisible and peer deltas fall to 2.7–3.2:1 | A11Y-01, DS-02, MOB-11, PD-11; gate CANVAS-INK 28, CONTRAST 16 | blocker | [#359](https://github.com/yalicohen12/Mosa/issues/359), [#149](https://github.com/yalicohen12/Mosa/issues/149) |
| U-03 | No theme choice, no `color-scheme` or `theme-color` meta | DS-03, MOB-13 | major | [#49](https://github.com/yalicohen12/Mosa/issues/49), [#191](https://github.com/yalicohen12/Mosa/issues/191) |

### WS2 Trust: one value, an honest verdict
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-04 | Five "values" for one stock (watchlist $188.28 weighted, page $185.94, Relative $208.01, MC median $183.40, share card P50), each labelled "Value" | PD-05 | major | [#362](https://github.com/yalicohen12/Mosa/issues/362) (regression of #11) |
| U-05 | The FCFF verdict lost its range bar, fair zone and confidence; `MosGauge` renders only for banks | PD-03 | major | [#68](https://github.com/yalicohen12/Mosa/issues/68) reopened |
| U-06 | Value ×5, price ×10, verdict ×3 on one screen; implied growth told 4× | PD-04 | major | [#364](https://github.com/yalicohen12/Mosa/issues/364) |
| U-07 | "Margin of safety −84%"; "Expected return −40.5%" reads as a forecast | PD-06 | major | [#365](https://github.com/yalicohen12/Mosa/issues/365) |
| U-08 | Freshness hidden in a closed `<details>` on FCFF | PD-12 | major | [#141](https://github.com/yalicohen12/Mosa/issues/141) |
| U-09 | Fake and mixed precision, "pt" for pp, mono costume, `toFixed` money, mixed date styles | PD-13, PD-17, DS-07; lint TOFIXED-MONEY 6 | minor | [#65](https://github.com/yalicohen12/Mosa/issues/65) |
| U-10 | Provisional values unmarked: the ≈ estimate is dead code on FCFF; a 12 s wait shows the default as live | MOT-2, PD-21 | minor | [#69](https://github.com/yalicohen12/Mosa/issues/69) reopened |
| U-11 | Two unlabelled Altman Z numbers on Quality (12.75 and 3.20) | PD-19 | minor | [#374](https://github.com/yalicohen12/Mosa/issues/374) |

### WS3 Focus, keyboard and assistive tech
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-12 | The fixed first-visit notice covers focused controls (3–11 per route) and 18–22% of a phone screen; the disclaimer appears 4× | A11Y-02, PD-14, MOB-6 | major (must K4) | [#361](https://github.com/yalicohen12/Mosa/issues/361) |
| U-13 | Busy buttons use `disabled`; focus drops to `<body>` after Run, Apply, Save; one pending row disables all rows | A11Y-03, FRM-2; lint DISABLED-BUSY 25 | major | [#366](https://github.com/yalicohen12/Mosa/issues/366) |
| U-14 | Peer editor: focus lost on remove, changes not announced, unknown tickers accepted, input disabled during recompute | A11Y-04, FRM-6 | major | [#368](https://github.com/yalicohen12/Mosa/issues/368) |
| U-15 | No focus ring on search and the palette; browser-default rings on links and summaries | A11Y-05, A11Y-18; lint OUTLINE-NONE 5 | major | [#367](https://github.com/yalicohen12/Mosa/issues/367) |
| U-16 | Search combobox: dangling `aria-controls`, Esc does not collapse, untuned keyboard | A11Y-12, FRM-7 | minor | [#140](https://github.com/yalicohen12/Mosa/issues/140) |
| U-17 | Sliders read raw decimals, two Tab stops per field, sheet lacks `aria-modal`; out-of-range input silently clamped; no minus key on iOS | A11Y-07, FRM-1, MOB-8 | major | [#153](https://github.com/yalicohen12/Mosa/issues/153) |
| U-18 | Single-key shortcuts cannot be turned off (2.1.4) | A11Y-06 | major | [#375](https://github.com/yalicohen12/Mosa/issues/375) |
| U-19 | Forced colours hide the current view and the selected scenario | A11Y-08 | major | [#152](https://github.com/yalicohen12/Mosa/issues/152) |
| U-20 | No skip link; no `<main>` on settings and journal; heading jump; unlabelled breadcrumb; empty `th` | A11Y-10, A11Y-11, A11Y-16 | minor | [#376](https://github.com/yalicohen12/Mosa/issues/376) |
| U-21 | 14 identical "View as table" toggles; charts without visible summaries; football field by hue only | A11Y-13, A11Y-14 | minor | [#377](https://github.com/yalicohen12/Mosa/issues/377) |
| U-22 | Targets: 4 real AA failures, 292 touch shortfalls, 19–22 px icon buttons | A11Y-19, MOB-9; gate TARGET-SIZE 678 | major (must A1) | [#59](https://github.com/yalicohen12/Mosa/issues/59) |

### WS4 Structure and information architecture
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-23 | Two company shells, three nav vocabularies, three levels deep; ⌘K and copy stale; sub-tab not in the URL | PD-01, PD-07, PD-16, MOT-3 | blocker | [#363](https://github.com/yalicohen12/Mosa/issues/363) (regression of #79/#97) |
| U-24 | View links overlap at 390/360 px (`Workspace.tsx:145` `min-w-0`) | MOB-1, A11Y-09, PD-15; gate TEXT-OVERLAP 20 | major | [#358](https://github.com/yalicohen12/Mosa/issues/358) |
| U-25 | Modal assumption editor hides the chart and the verdict it changes | PD-08 | major | [#369](https://github.com/yalicohen12/Mosa/issues/369), [#174](https://github.com/yalicohen12/Mosa/issues/174), [#155](https://github.com/yalicohen12/Mosa/issues/155) |
| U-26 | Home is not an overview: no change since last visit, no TKC, no first-run help, empty watchlist renders nothing | PD-10 | major | [#380](https://github.com/yalicohen12/Mosa/issues/380), [#139](https://github.com/yalicohen12/Mosa/issues/139), [#189](https://github.com/yalicohen12/Mosa/issues/189) |
| U-27 | Tickers are not links and have no previews | PD-09 | major | [#381](https://github.com/yalicohen12/Mosa/issues/381), [#142](https://github.com/yalicohen12/Mosa/issues/142) |
| U-28 | Relative: 20 panels, no question, unlabelled football field, no series palette | PD-11, DS-09 | major (must A1, D1) | [#138](https://github.com/yalicohen12/Mosa/issues/138) |
| U-29 | Monte Carlo: the editor comes before the story; no before/after cue on re-run | PD-20, MOT-7 | minor | [#137](https://github.com/yalicohen12/Mosa/issues/137), [#123](https://github.com/yalicohen12/Mosa/issues/123) |
| U-30 | Financials: dual axis in one colour, descriptive titles, no stated question | PD-18 | minor (must A1) | [#386](https://github.com/yalicohen12/Mosa/issues/386) |
| U-31 | Sensitivity: blank rows and a bare "g" axis; tornado without a price rule | PD-22 | minor | [#382](https://github.com/yalicohen12/Mosa/issues/382) (partial regression of #266) |

### WS5 Mobile and forms
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-32 | FCFF Valuation has no docked result bar on phones; assumptions are a full-screen drawer with no scrim, swipe or detent | MOB-3, MOB-4 | major | [#58](https://github.com/yalicohen12/Mosa/issues/58) reopened |
| U-33 | No bottom navigation; views scroll away | MOB-2 | major | [#379](https://github.com/yalicohen12/Mosa/issues/379) |
| U-34 | Inputs at 13.1 px, so iOS zooms on every focus | MOB-7 | major (must D1) | [#370](https://github.com/yalicohen12/Mosa/issues/370) |
| U-35 | Tables on phones: unlabelled, unfocusable scrollers, 12.3 px, no sticky column | MOB-10, A11Y-15 | major | [#378](https://github.com/yalicohen12/Mosa/issues/378) |
| U-36 | MC marker labels overprint at 360 px | MOB-11 | major | [#137](https://github.com/yalicohen12/Mosa/issues/137) |
| U-37 | At 200% text the verdict tiles clip the value | MOB-12 | major (must D2) | [#151](https://github.com/yalicohen12/Mosa/issues/151) |
| U-38 | MC sheet: no grabber, detents, safe area; `dvh`; two-column labels | MOB-5 | minor | [#137](https://github.com/yalicohen12/Mosa/issues/137) |
| U-39 | Placeholder-as-label, form-level errors, no focus on error, unmarked required, generic buttons, toast-only errors | FRM-3, FRM-4, FRM-5, FRM-8, A11Y-17 | major (must I1, V2, V3) | [#371](https://github.com/yalicohen12/Mosa/issues/371) |
| U-40 | Saved-scenario and journal rows: four tiny buttons, Delete beside Update, no undo | MOB-14 | major (must S5) | [#385](https://github.com/yalicohen12/Mosa/issues/385) |

### WS6 Design-system foundations
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-41 | Three hand-written hex themes, two accents, two dark grounds; dark muted text APCA Lc 47; DESIGN.md contradicts the code | DS-04, DS-11 | major | [#372](https://github.com/yalicohen12/Mosa/issues/372), [#152](https://github.com/yalicohen12/Mosa/issues/152) |
| U-42 | 23 font sizes, 15 px root, 11 px uppercase eyebrows and tabs, 10–11 px chart text | DS-06, PD-16 | major | [#151](https://github.com/yalicohen12/Mosa/issues/151) |
| U-43 | Accent overloaded (fair, value, chips, flash); direction aliased to valuation; no series palette; sRGB 3-stop heat ramp without legend | DS-08, DS-09, DS-10, DS-14 | major | [#383](https://github.com/yalicohen12/Mosa/issues/383) |
| U-44 | Radius, shadow and padding drift; raw colours; `backdrop-filter` without fallback | DS-12, DS-13; lint RAW-HEX 4, BACKDROP 3 | minor | [#387](https://github.com/yalicohen12/Mosa/issues/387) |

### WS7 Motion
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-45 | Global reduced-motion kill switch deletes the verdict-change cue; durations outside tokens | MOT-5, MOT-6, DS-15 | minor | [#384](https://github.com/yalicohen12/Mosa/issues/384) |
| U-46 | The headline never tweens on discrete changes; no "was" cue | MOT-1 | minor | [#64](https://github.com/yalicohen12/Mosa/issues/64) |
| U-47 | View switches unmount and show a 500 ms skeleton; no view transitions | MOT-3 | minor | [#192](https://github.com/yalicohen12/Mosa/issues/192) |
| U-48 | Sheets and popovers appear and vanish in one frame | MOT-4 | minor | [#388](https://github.com/yalicohen12/Mosa/issues/388) |
| U-49 | `aria-busy` flips on every drag step | MOT-8 | minor | [#63](https://github.com/yalicohen12/Mosa/issues/63) |

### WS8 Verification
| ID | Finding | Sources | Sev | Issue |
|---|---|---|---|---|
| U-50 | Nothing renders the app in CI; gate detectors report known false positives (media-alt 100, most target-size) | A11Y T1, gate triage | major (must T1) | [#373](https://github.com/yalicohen12/Mosa/issues/373) |

**Kept as is (passes worth protecting):**
- One debounced live-region pair that announces settled results.
- Every canvas in a named `role="img"` with a table view.
- Focus is restored from ⌘K and the Expand dialog; tabs follow APG.
- No page-level horizontal scroll at 320 px.
- The drag recompute is live (20–45 ms), and the JS springs are well built.
- Titles are unique per route; route focus moves to the h1.
- The blue/orange valuation hues (CVD-safe); red is used for errors only.

## 6. Workstreams and phases

Each item is a small PR to `dev`, gated by tests, CI and a gate run (light and dark, 1440 and 390) before the next. P0 is reserved for trust and blockers.

### Phase A: blockers and trust
Goal: one theme, legible charts, one value, focus never hidden, one shell. The cheap root-cause fixes go first.

1. [#358](https://github.com/yalicohen12/Mosa/issues/358) view-link overlap (P0, S): one class, clears 20 gate findings.
2. [#359](https://github.com/yalicohen12/Mosa/issues/359) chart colours from the container (P0, S): clears `DR-CONTRAST` and most `DR-CANVAS-INK`.
3. [#49](https://github.com/yalicohen12/Mosa/issues/49) / [#191](https://github.com/yalicohen12/Mosa/issues/191) theme plumbing (step 2 of §4).
4. [#360](https://github.com/yalicohen12/Mosa/issues/360) remove the forced panel (P0, M): ships alone.
5. [#361](https://github.com/yalicohen12/Mosa/issues/361) notice in flow and `scroll-padding` (P0, S).
6. [#362](https://github.com/yalicohen12/Mosa/issues/362) one value with a named basis (P0, S).
7. [#68](https://github.com/yalicohen12/Mosa/issues/68) verdict hero with gauge for every company (reopened).
8. [#365](https://github.com/yalicohen12/Mosa/issues/365) premium wording and no "expected return".
9. [#366](https://github.com/yalicohen12/Mosa/issues/366) `Button busy`; [#367](https://github.com/yalicohen12/Mosa/issues/367) focus rings.
10. [#363](https://github.com/yalicohen12/Mosa/issues/363) one company shell (P0, M; ADR 031).
11. [#373](https://github.com/yalicohen12/Mosa/issues/373) axe and gate in CI, so Phase A cannot regress.

### Phase B: structure and IA
Goal: the first screen answers the first question once; every view has a question; home is the review surface.

- **Verdict and value:** [#364](https://github.com/yalicohen12/Mosa/issues/364) say it once · [#141](https://github.com/yalicohen12/Mosa/issues/141) freshness · [#65](https://github.com/yalicohen12/Mosa/issues/65) precision · [#69](https://github.com/yalicohen12/Mosa/issues/69) ≈ and provisional states · [#374](https://github.com/yalicohen12/Mosa/issues/374) Altman labels.
- **Workbench:** [#369](https://github.com/yalicohen12/Mosa/issues/369) docked assumptions · [#174](https://github.com/yalicohen12/Mosa/issues/174) diff summary.
- **Home:** [#380](https://github.com/yalicohen12/Mosa/issues/380) review inbox · [#189](https://github.com/yalicohen12/Mosa/issues/189) watchlist rows · [#139](https://github.com/yalicohen12/Mosa/issues/139) first run.
- **Views:** [#138](https://github.com/yalicohen12/Mosa/issues/138) Relative · [#137](https://github.com/yalicohen12/Mosa/issues/137) / [#123](https://github.com/yalicohen12/Mosa/issues/123) Odds · [#382](https://github.com/yalicohen12/Mosa/issues/382) sensitivity · [#381](https://github.com/yalicohen12/Mosa/issues/381) ticker hovercards.
- **System:** [#372](https://github.com/yalicohen12/Mosa/issues/372) alias layer · [#383](https://github.com/yalicohen12/Mosa/issues/383) roles · [#151](https://github.com/yalicohen12/Mosa/issues/151) type scale · [#152](https://github.com/yalicohen12/Mosa/issues/152) contrast check.

### Phase C: mobile and forms
Goal: on a phone, open a ticker, see the value and margin, nudge an input and see how wrong you could be, without zoom, overlap or lost focus.

- **Layout:** [#58](https://github.com/yalicohen12/Mosa/issues/58) docked bar and bottom sheet (reopened) · [#379](https://github.com/yalicohen12/Mosa/issues/379) bottom tab bar · [#378](https://github.com/yalicohen12/Mosa/issues/378) tables.
- **Inputs and targets:** [#370](https://github.com/yalicohen12/Mosa/issues/370) 16 px inputs · [#59](https://github.com/yalicohen12/Mosa/issues/59) targets · [#153](https://github.com/yalicohen12/Mosa/issues/153) NumberField.
- **Forms:** [#371](https://github.com/yalicohen12/Mosa/issues/371) labels and errors · [#368](https://github.com/yalicohen12/Mosa/issues/368) peer editor · [#385](https://github.com/yalicohen12/Mosa/issues/385) row actions · [#140](https://github.com/yalicohen12/Mosa/issues/140) search.
- **Accessibility:** [#375](https://github.com/yalicohen12/Mosa/issues/375) shortcuts switch · [#376](https://github.com/yalicohen12/Mosa/issues/376) structure · [#377](https://github.com/yalicohen12/Mosa/issues/377) chart alternatives.

### Phase D: polish and motion
Goal: changes are legible and spatially clear, and reduced-motion users keep the cues.

- [#384](https://github.com/yalicohen12/Mosa/issues/384) per-effect reduced motion and duration tokens.
- [#64](https://github.com/yalicohen12/Mosa/issues/64) tween discrete changes.
- [#192](https://github.com/yalicohen12/Mosa/issues/192) view transitions (after #363).
- [#388](https://github.com/yalicohen12/Mosa/issues/388) sheet and popover enter/exit.
- [#63](https://github.com/yalicohen12/Mosa/issues/63) steady `aria-busy`.
- [#386](https://github.com/yalicohen12/Mosa/issues/386) Financials charts.
- [#387](https://github.com/yalicohen12/Mosa/issues/387) shape tokens and drift check.
- [#149](https://github.com/yalicohen12/Mosa/issues/149) incremental ECharts.
- [#175](https://github.com/yalicohen12/Mosa/issues/175) keyboard navigation.
- [#142](https://github.com/yalicohen12/Mosa/issues/142) Compare: recommended P3, after #381 shows a need.

## 7. Acceptance metrics

Measured on the fixtures build over the 11 routes, light and dark, 1440 and 390. Phase A must not merge a regression in any of these, and [#373](https://github.com/yalicohen12/Mosa/issues/373) enforces them in CI.

| Metric | Today | Target |
|---|---|---|
| Dashboard rubric (`ref-design-review-rubric.md`), every scored page type | 69% mean; 3 must-checks at 0 | **≥ 80%, no must-check at 0** |
| Gate on core routes: `DR-CONTRAST`, `DR-MIXED-THEME`, `DR-TEXT-OVERLAP`, `DR-CANVAS-INK` | 16 / 11 / 20 / 28 | **0** |
| Gate `DR-TARGET-SIZE` (2.5.8 with the spacing exception; 44 px under `pointer: coarse`) | 4 real AA, 292 touch | **0 real AA, 0 touch on core controls** |
| Gate `DR-MEDIA-ALT` (detector accepts a named `role=img` ancestor) | 100 (false positives) | **0** |
| axe-core wcag22aa, serious and critical | 5 rules | **0** |
| Accessibility rubric | 61%; K4, C1, T1 at 0 | **≥ 85%, no must at 0** |
| Mobile rubric | 52%; A1, D1, D2 at 0 | **≥ 80%, no must at 0** |
| Forms rubric | 45%; 7 musts at 0 | **≥ 80%, no must at 0** |
| Motion rubric | 92% | stays ≥ 90%, with MOT-1, MOT-3, MOT-4 closed |
| UI lint: DISABLED-BUSY, OUTLINE-NONE, RAW-HEX, TOFIXED-MONEY, BACKDROP | 25 / 5 / 4 / 6 / 3 | **0** (documented allows only) |
| Values for one stock across home, page, share card | 5 different numbers | **1 base value; every other value names its basis** |

## 8. Issues

Tracking: [#389](https://github.com/yalicohen12/Mosa/issues/389). Legend: **new** = filed from these reviews; **reopened** = shipped, then regressed (evidence in the reopening comment); **updated** = existing issue, new evidence and a concrete fix added as a comment.

| Issue | Title | Pri | Phase | Status | Findings |
|---|---|---|---|---|---|
| [#358](https://github.com/yalicohen12/Mosa/issues/358) | Fix the overlapping company view links at phone widths | P0 | A | new | U-24 |
| [#359](https://github.com/yalicohen12/Mosa/issues/359) | Resolve chart and inline colours from the chart's container | P0 | A | new | U-02 |
| [#360](https://github.com/yalicohen12/Mosa/issues/360) | Remove the forced-dark company panel | P0 | A | new | U-01 |
| [#361](https://github.com/yalicohen12/Mosa/issues/361) | Stop the first-visit notice from covering focus and content | P0 | A | new | U-12 |
| [#362](https://github.com/yalicohen12/Mosa/issues/362) | Show one Mosa value with a named basis on every surface | P0 | A | new, regression | U-04 |
| [#363](https://github.com/yalicohen12/Mosa/issues/363) | Use one company shell and one view vocabulary | P0 | A | new, regression | U-23 |
| [#68](https://github.com/yalicohen12/Mosa/issues/68) | Margin-of-safety gauge (verdict hero for every company) | P1 | A | reopened | U-05 |
| [#365](https://github.com/yalicohen12/Mosa/issues/365) | Negative margin of safety as a premium; drop "expected return" | P1 | A | new | U-07 |
| [#366](https://github.com/yalicohen12/Mosa/issues/366) | Busy state on Button so saves and runs keep focus | P1 | A | new | U-13 |
| [#367](https://github.com/yalicohen12/Mosa/issues/367) | Visible focus ring on search, palette, links and disclosures | P1 | A | new | U-15 |
| [#373](https://github.com/yalicohen12/Mosa/issues/373) | Run axe and the rendered design gate in CI | P1 | A | new | U-50 |
| [#49](https://github.com/yalicohen12/Mosa/issues/49) | Persisted light/dark theme toggle | P1 | A | updated | U-03 |
| [#191](https://github.com/yalicohen12/Mosa/issues/191) | `light-dark()`/`color-mix` tokens and `color-scheme` meta | P3 | A | updated | U-03 |
| [#364](https://github.com/yalicohen12/Mosa/issues/364) | Say each number once on the Valuation view | P1 | B | new | U-06 |
| [#369](https://github.com/yalicohen12/Mosa/issues/369) | Dock the assumptions panel beside the results | P1 | B | new | U-25 |
| [#372](https://github.com/yalicohen12/Mosa/issues/372) | Adopt the generated theme roles behind the shadcn names | P1 | B | new | U-41 |
| [#69](https://github.com/yalicohen12/Mosa/issues/69) | Local value estimate while dragging (≈ and provisional states) | P1 | B | reopened | U-10 |
| [#65](https://github.com/yalicohen12/Mosa/issues/65) | Number typography | P1 | B | updated | U-09 |
| [#374](https://github.com/yalicohen12/Mosa/issues/374) | Explain the two Altman Z numbers on Quality | P2 | B | new | U-11 |
| [#380](https://github.com/yalicohen12/Mosa/issues/380) | Home as a review inbox | P2 | B | new | U-26 |
| [#381](https://github.com/yalicohen12/Mosa/issues/381) | Link every ticker with a context hovercard | P2 | B | new | U-27 |
| [#382](https://github.com/yalicohen12/Mosa/issues/382) | Sensitivity and tornado: no blank rows, labelled axis, price rule | P2 | B | new, regression | U-31 |
| [#383](https://github.com/yalicohen12/Mosa/issues/383) | Separate valuation, direction, series and heat roles | P2 | B | new | U-43 |
| [#141](https://github.com/yalicohen12/Mosa/issues/141) | Data-quality badge (and freshness line) | P2 | B | updated | U-08 |
| [#174](https://github.com/yalicohen12/Mosa/issues/174) | Changed-fields summary | P2 | B | updated | U-25 |
| [#139](https://github.com/yalicohen12/Mosa/issues/139) | Example tickers on first visit | P2 | B | updated | U-26 |
| [#138](https://github.com/yalicohen12/Mosa/issues/138) | Simplify Relative | P2 | B | updated | U-28 |
| [#137](https://github.com/yalicohen12/Mosa/issues/137) | Monte Carlo as an odds-first story | P2 | B | updated | U-29, U-36, U-38 |
| [#151](https://github.com/yalicohen12/Mosa/issues/151) | Respect OS text scale | P2 | B | updated | U-37, U-42 |
| [#152](https://github.com/yalicohen12/Mosa/issues/152) | Automated contrast check over the tokens | P2 | B | updated | U-19, U-41 |
| [#155](https://github.com/yalicohen12/Mosa/issues/155) | Container queries for narrow layouts | P2 | B | updated | U-25 |
| [#189](https://github.com/yalicohen12/Mosa/issues/189) | Watchlist on verdict tokens | P3 | B | updated | U-26 |
| [#58](https://github.com/yalicohen12/Mosa/issues/58) | Mobile results-first with sticky bar and bottom sheet | P1 | C | reopened | U-32 |
| [#370](https://github.com/yalicohen12/Mosa/issues/370) | 16 px inputs on touch devices | P1 | C | new | U-34 |
| [#371](https://github.com/yalicohen12/Mosa/issues/371) | Visible labels, per-field errors, focus on the first error | P1 | C | new | U-39 |
| [#368](https://github.com/yalicohen12/Mosa/issues/368) | Peer editor: keep focus, announce, known tickers only | P1 | C | new | U-14 |
| [#59](https://github.com/yalicohen12/Mosa/issues/59) | Target sizes, slider text, announcements | P1 | C | updated | U-22 |
| [#375](https://github.com/yalicohen12/Mosa/issues/375) | Turn off single-key shortcuts | P2 | C | new | U-18 |
| [#376](https://github.com/yalicohen12/Mosa/issues/376) | Skip link, landmarks, heading order, table headers | P2 | C | new | U-20 |
| [#377](https://github.com/yalicohen12/Mosa/issues/377) | Chart summaries, contextual table toggles, non-colour cues | P2 | C | new | U-21 |
| [#378](https://github.com/yalicohen12/Mosa/issues/378) | Tables on phones | P2 | C | new | U-35 |
| [#379](https://github.com/yalicohen12/Mosa/issues/379) | Bottom tab bar on phones | P2 | C | new | U-33 |
| [#385](https://github.com/yalicohen12/Mosa/issues/385) | Row actions: overflow menu and undo on delete | P2 | C | new | U-40 |
| [#153](https://github.com/yalicohen12/Mosa/issues/153) | Shared NumberField | P2 | C | updated | U-17 |
| [#140](https://github.com/yalicohen12/Mosa/issues/140) | Accessible search combobox | P2 | C | updated | U-16 |
| [#384](https://github.com/yalicohen12/Mosa/issues/384) | Per-effect reduced motion | P2 | D | new | U-45 |
| [#386](https://github.com/yalicohen12/Mosa/issues/386) | Financials charts: no dual axis, takeaway titles | P3 | D | new | U-30 |
| [#387](https://github.com/yalicohen12/Mosa/issues/387) | Shape tokens and drift check | P3 | D | new | U-44 |
| [#388](https://github.com/yalicohen12/Mosa/issues/388) | Animate sheets and popovers | P3 | D | new | U-48 |
| [#64](https://github.com/yalicohen12/Mosa/issues/64) | ≈ marker and animated numbers | P1 | D | updated | U-46 |
| [#63](https://github.com/yalicohen12/Mosa/issues/63) | No dimming while pending | P1 | D | updated | U-49 |
| [#192](https://github.com/yalicohen12/Mosa/issues/192) | View transitions | P3 | D | updated | U-47 |
| [#149](https://github.com/yalicohen12/Mosa/issues/149) | Incremental ECharts and one theme reader | P2 | D | updated | U-02 |
| [#175](https://github.com/yalicohen12/Mosa/issues/175) | Keyboard navigation for results, tabs, heatmap | P2 | D | updated | U-18 |
| [#142](https://github.com/yalicohen12/Mosa/issues/142) | Compare view (recommend P3) | P2 | D | updated | U-27 |

Closed issues the reviews named:
- **Not reopened**, because the shipped feature still works where it was built and the gap is new: #11 (watchlist added later, re-filed as #362), #79 and #97 (route-level URL state works; the new sub-tabs are covered in #363), #266 (partial, re-filed as #382), #26 (disclaimer exists; its form is #361) and #55 (folded into the reopened #68).
- **Not regressed:** #153 and #192 are still open.

## 9. Conflicts with earlier plans

| Earlier text | Shipped / found | Resolution |
|---|---|---|
| Plan 05 §5.2: top bar with Watchlist / Compare / ◐ and routes `summary/dcf/risk/peers` | Workspace rail for FCFF, old tabs for banks, no ADR | §3.1 and ADR 031 replace it |
| `DESIGN.md` v1 "Analyst's Ledger": light paper, follow the system, no gradients, one typeface | Forced-dark `.co-panel` with gradients and mono | The code changes (ADR 032, [#360](https://github.com/yalicohen12/Mosa/issues/360)); `DESIGN.md` v2 draft replaces v1 in [#372](https://github.com/yalicohen12/Mosa/issues/372) |
| Plan 05 §6.2 thresholds ±15% on upside; `DESIGN.md` "neutral between ±15%" | Code and `PRODUCT.md` use ±20% on MoS (#215) | ±20% on MoS is current; recorded in the plan 05 status note, and the live `DESIGN.md` wording is fixed when v2 replaces it ([#372](https://github.com/yalicohen12/Mosa/issues/372)) |
| Plan 05 §6.2: show MoS only when positive | Code shows "−84%" | Plan is right; [#365](https://github.com/yalicohen12/Mosa/issues/365) |
| Plan 01 §10.2 verdict buckets "Cheap…/Expensive" | Code uses Undervalued / Fair / Overvalued | Plan 01 wording fixed in this change |
| Compare view: plan 01 Later (L4), plan 05 P2 (#142) | — | Hovercards first ([#381](https://github.com/yalicohen12/Mosa/issues/381)); Compare P3 |
| `docs/roadmap/ui-ux-review.md` gap matrix | Describes a tab layout that no longer exists | Marked historical; superseded by this plan and the issues |
| Plan 01 Q3, persona: owner vs "eventually the public" | Decides whether first-run onboarding matters now | ADR 012 says public self-hosted: first-run help stays in scope ([#139](https://github.com/yalicohen12/Mosa/issues/139), [#380](https://github.com/yalicohen12/Mosa/issues/380)) |
