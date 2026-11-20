# 07 · Modern web platform audit and plan (frontend + static serving)

> **Tracking issue:** [#205](https://github.com/yalicohen12/Mosa/issues/205) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

**TL;DR**
1. Production serving is the cheapest win. FastAPI serves a 941 kB JS bundle with no compression (it would be 257 kB with brotli or 303 kB with gzip), no `Cache-Control`, no security headers, and no SPA fallback (`app/main.py:21-23`). One middleware and one `StaticFiles` subclass fix all of it.
2. The slider loop is the INP risk. Every slider `input` re-renders the whole DCF page, because three components subscribe to the entire zustand store and no result card is memoised. Each server response then rebuilds every chart with `setOption(option, true)`. The cost is rendering fan-out, not computation, so the fix is selectors, `memo`, and incremental chart updates rather than workers.
3. A single chunk ships ECharts (about half the bundle) to the Search page, which draws no charts. ECharts already uses modular `echarts/core` imports. What is missing is route- and tab-level `lazy()` and per-chart `echarts.use()`. The 1500 kB warning limit hides this today.
4. Accessibility gaps block real use. Heatmap click-to-apply works only with a mouse. The tabs are not in the URL and have no keyboard or tabpanel semantics. One bad input triggers up to three `role="alert"` announcements. The `15px` root font overrides OS text scale. Several colours fail contrast (`--pos` 4.04:1, the warn badge 3.22:1, stale text 2.36:1).
5. Sequencing: Phase 0 covers serving and headers (days). Phase 1 covers bundle and INP (about 2 weeks). Phase 2 covers accessibility (about 2 weeks). Phase 3 covers the modern CSS refresh and PWA/offline (multi-week). Issues: tracking issue [#205](https://github.com/yalicohen12/Mosa/issues/205).

Reference: Chrome "modern-web-guidance" skill (guides cited as `category/file.md`). Mosa locations are `file:line` on the current branch. Measurements come from `npm --prefix web run build` (Vite 8.3.8). `web/dist` was deleted afterwards.

---

## Contents
- [1. Baseline measurements](#1-baseline-measurements)
- [2. Browser support policy](#2-browser-support-policy)
- [3. Serving: caching, compression, SPA fallback, headers](#3-serving-caching-compression-spa-fallback-headers)
- [4. Bundle and code-splitting](#4-bundle-and-code-splitting)
- [5. Core Web Vitals: the slider loop (INP), LCP, CLS](#5-core-web-vitals-the-slider-loop-inp-lcp-cls)
- [6. Client-side work: scheduler.yield, workers](#6-client-side-work-scheduleryield-workers)
- [7. Navigation: prefetch, speculation rules, view transitions, tabs in the URL](#7-navigation-prefetch-speculation-rules-view-transitions-tabs-in-the-url)
- [8. Accessibility](#8-accessibility)
- [9. Forms and numeric inputs](#9-forms-and-numeric-inputs)
- [10. Modern CSS](#10-modern-css)
- [11. Popover, dialog, tooltips](#11-popover-dialog-tooltips)
- [12. Security headers and DOM sinks](#12-security-headers-and-dom-sinks)
- [13. PWA and offline](#13-pwa-and-offline)
- [14. Phases and priorities](#14-phases-and-priorities)
- [15. Explicitly not recommended](#15-explicitly-not-recommended)

---

## 1. Baseline measurements

| Asset | Raw | gzip -9 | brotli |
|---|---|---|---|
| `assets/index-*.js` (single chunk) | 941,135 B | 302,975 B | 256,719 B |
| `assets/index-*.css` | 11,968 B | 3,289 B | 2,875 B |
| `index.html` | 454 B | – | – |
| fixture `relative.json` (API-shaped) | 17,608 B | 6,307 B | – |
| fixture `company.json` (260 weekly prices) | 9,709 B | 2,945 B | – |

Source-map composition (unminified source bytes, which show the proportions only): react-dom 620 kB, all `echarts/*` + `zrender/*` ≈ 1.9 MB, react-router 369 kB, @tanstack 168 kB, app code < 60 kB. ECharts plus zrender is roughly 55% of the bundle. **Every route pays for it**, including `/`, which draws no chart.

`vite.config.ts:8` sets `chunkSizeWarningLimit: 1500`, which hides the warning. There is no CI bundle budget.

## 2. Browser support policy

SKILL.md ("Reactive Policy Discovery") says to write a support policy down so that fallbacks are decided once. Mosa is self-hosted and single-user, so a forward-leaning policy is reasonable:

> **Browser support:** Baseline *Widely available* features are used without fallbacks. Baseline *Newly available* features are allowed with feature detection and graceful degradation. *Limited availability* features (anchor positioning, `interestfor`, scroll-state queries, `scheduler.*`, speculation rules, `<meta name="text-scale">`) are progressive enhancement only, with a fallback of 20 lines or fewer and no new dependencies.

Put the policy in the repo agent-instructions file (`AGENTS.md`). Leave Vite's default `build.target` (Baseline widely available in Vite 7+) and the `tsconfig.app.json` `"target": "es2023"` as they are. The guide statuses below follow this policy.

## 3. Serving: caching, compression, SPA fallback, headers

`app/main.py:21-23` mounts `StaticFiles(directory=_dist, html=True)` at `/`. Findings:

| # | Finding | Guide | Effect |
|---|---|---|---|
| S1 | No compression. Uvicorn sends the 941 kB JS uncompressed. | performance/performance.md (CRP) | About 3.7x more bytes on every cold load. |
| S2 | No `Cache-Control`. Starlette sends only `ETag`/`Last-Modified`, so content-hashed `assets/index-DEdKED31.js` is revalidated on every load. | performance/performance.md, "Service Workers & Caching Strategies" ("CacheFirst for static, versioned assets") | Extra round trip per asset. Hashes are not used. |
| S3 | `index.html` has no `no-cache`. A heuristic cache can serve an old shell that points at deleted hashed assets. | same ("DON'T bypass versioning") | Blank page after a deploy. |
| S4 | No SPA fallback (already known). Also, `/api/<typo>` falls through to the static mount, so a naive `index.html` fallback would answer an unknown API path with `200 text/html`. | – | The fallback must exclude `api/`. |
| S5 | No security headers (see §12). | security/security.md | – |

**Design (one file, `app/web.py`, mounted from `main.py`):**

```python
class SpaFiles(StaticFiles):
    """Hashed assets immutable, shell revalidated, client routes fall back to index.html."""
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            resp = await super().get_response(path, scope)
        except HTTPException as e:
            if e.status_code != 404 or path.startswith("api/") or "." in path.rsplit("/", 1)[-1]:
                raise
            resp = await super().get_response("index.html", scope)
        immutable = path.startswith("assets/")
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable" if immutable else "no-cache"
        return resp

app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)   # also compresses /api JSON
app.mount("/", SpaFiles(directory=_dist, html=True), name="web")
```

- Step 1 is `GZipMiddleware`. It is one line and also shrinks `/api/companies` and `/api/.../relative` JSON by about 65%.
- Step 2 (optional) is brotli pre-compression. A post-build script writes `*.br` next to each asset, and `SpaFiles` serves `path + ".br"` with `Content-Encoding: br` and `Vary: Accept-Encoding` when the request accepts it. That saves another 46 kB over gzip on the JS. Do this only after the code-split in §4, which shrinks the payoff.
- API `GET`s (`/api/companies/{t}`, `/api/tickers/search`) should send `Cache-Control: private, max-age=300` plus an `ETag`. Avoid `no-store`, because it disables bfcache (performance.md: "DON'T use `Cache-Control: no-store` for non-sensitive resources").

## 4. Bundle and code-splitting

Current state:
- `web/src/theme.ts:1-7` already uses modular `echarts/core` with explicit `echarts.use([...])`, which is good. But that one module registers *every* chart type (Bar, Line, Scatter, Heatmap, VisualMap, MarkArea, MarkLine), and every chart component imports it. The result is a single graph node.
- `web/src/main.tsx:6` imports `CompanyPage` and `SearchPage` statically. `pages/Pages.tsx:5-10` imports all four tab bodies statically.

Plan (guide: performance/performance.md, "JavaScript Code-Splitting": "DO use dynamic imports … DON'T ship a single, enormous app.js bundle"):

```
entry (React, router, query, Search page)          ~ target ≤ 120 kB br
 ├─ lazy: CompanyPage + DCF tab + charts/core       (echarts core, Line, Bar, MarkLine/Area, Grid, Tooltip)
 │    ├─ lazy: MonteCarloTab                        (Bar + Line only; no new echarts deps)
 │    └─ lazy: RelativeTab                          (Scatter added here)
 └─ vendor chunk (react, react-dom) via manualChunks  (long-lived immutable cache)
```

1. In `main.tsx`: `const CompanyPage = lazy(() => import('./pages/CompanyPage'))` wrapped in `<Suspense fallback={<RouteSkeleton/>}>`. Split `Pages.tsx` into `SearchPage.tsx` and `CompanyPage.tsx`.
2. In `Pages.tsx:98-99`: lazy-load `MonteCarloTab` and `RelativeTab` (they hold 16 kB of source each plus their chart options).
3. Replace the global `echarts.use` in `theme.ts:7` with per-component registration (`echarts.use` is idempotent): `Relative.tsx` registers `ScatterChart`, and so on. Once §8.3 replaces the heatmap with a table, `HeatmapChart` and `VisualMapComponent` go away entirely.
4. Remove `chunkSizeWarningLimit` and add a size budget check to CI (a 20-line node script that fails when any entry chunk exceeds its budget after brotli).
5. Prefetch the company chunk while idle on the Search page (see §7).

Expected result: the Search route drops from 257 kB to roughly 100–120 kB brotli. This is an estimate to verify after the split. Repeat visits fetch nothing once §3 headers ship.

## 5. Core Web Vitals: the slider loop (INP), LCP, CLS

### 5.1 What happens on one slider `input` event today

```
<input type=range> onChange                SliderField.tsx:50-53
 └─ store.set(field, v)                     store.ts:29-40  (new assumptions object)
     ├─ ReadyCompany re-renders             Pages.tsx:63    useAssumptions() — whole store
     │   ├─ CompanyHeader                   Results.tsx:11  useAssumptions() — whole store
     │   ├─ AssumptionPanel (~25 SliderFields, new closures each) AssumptionPanel.tsx:61
     │   ├─ PriceValueChart, ValuationSummary, ForecastTable (13 rows × ~14 cols),
     │   │   ReverseDcfCard, SensitivityHeatmap — none memoised
     │   └─ useValuation/useSensitivity: JSON.stringify for query keys, debounce timers reset
     └─ (150 ms / 300 ms later) fetch → val.data changes →
         PriceValueChart option rebuilt → setOption(option, true)  theme.ts:42 (notMerge = full rebuild, 260-pt series)
         SensitivityHeatmap option rebuilt → setOption(..., true)
         .tile aria-live re-announces                               Results.tsx:29
```

React treats `input` as a discrete event, so all of this render work runs synchronously inside the interaction (it counts as **processing duration**). The ECharts rebuilds run in effects after the response, so they show up as **input delay** for the *next* slider event while the user is still dragging. Guide: performance/identify-inp-causes.md (split INP into input delay, processing, presentation).

### 5.2 Fixes (in order of payoff)

1. **Narrow subscriptions** (zustand selectors). `ReadyCompany` needs only `live`, `init`, and `set`. `CompanyHeader` needs `scenario` and `applyScenario`. `AssumptionPanel` passes primitives to each field.
   ```tsx
   const live = useAssumptions((s) => (s.ticker === company.ticker && s.defaults === company.default_assumptions ? s.assumptions : null))
   const set = useAssumptions((s) => s.set)
   ```
2. **Memoise the leaf components**: `memo(SliderField)` with a stable `onChange` (pass `name` plus the store's stable `set` instead of a fresh closure per render at `AssumptionPanel.tsx:75`). Also `memo` on `ValuationSummary`, `ForecastTable`, `ReverseDcfCard`, `PriceValueChart`, and `SensitivityHeatmap`, which are all keyed on server data that does not change while the user drags.
3. **Incremental chart updates**. In `useEChart`, use `setOption(option, { lazyUpdate: true, replaceMerge: ['series'] })` instead of `notMerge: true`. In `PriceValueChart`, split the static price series from the `markLine` that moves, so a new `live` value updates one series instead of rebuilding the axes and the 260-point line.
4. **One theme reader**. `useChartTheme` (`theme.ts:18`) calls `getComputedStyle` per chart instance on mount, and the Relative tab mounts 7 charts. Read once into a module-level store with a single `matchMedia` listener (`useSyncExternalStore`). This also fixes the `light-dark()` resolution problem in §10.
5. **Containment**. Below-the-fold cards in long tabs (Relative `HistoryCharts`, `PeersPanel`, MC `Breakeven`, `ForecastTable`) get `content-visibility: auto; contain-intrinsic-size: auto 320px` (performance/defer-rendering-heavy-content.md, performance/interactions-in-complex-layouts.md). Never apply it to the header, panel, or first card, which are above the fold. `.chart` containers already have explicit heights (`index.css:92`), so ECharts measures correctly.
6. **Measure** (performance/identify-inp-causes.md). Load `web-vitals/attribution` in dev and log `onINP` subparts plus the longest Long Animation Frames script to the console:
   ```ts
   if (import.meta.env.DEV) void import('web-vitals/attribution').then(({ onINP }) => onINP((m) => console.table({ value: m.value, ...m.attribution }), { reportAllChanges: true }))
   ```
   **Budget:** INP ≤ 200 ms while dragging any DCF slider with 4x CPU throttling, and processing ≤ 16 ms per `input` event.

### 5.3 Relative tab: avoid the network for the blend weight

`Relative.tsx:18` and `hooks.ts:55-63` refetch `/relative?dcf_weight=w` for each slider position. That creates 21 cache entries, each with a 300 ms debounce and a round trip. The rule is linear, as `BlendCard` documents at `Relative.tsx:63`: *Blend = w × DCF + (1 − w) × relative*. The payload already contains `r.dcf` and `r.relative_value` (low/mid/high). Compute the blend on the client (including the "other side unavailable → weight 0/1" fallback), and fetch `/relative` once per ticker. The slider then responds within one frame with no stale dimming.

### 5.4 LCP

- On `/`, the LCP element is the `<h1>` and nothing renders until the 941 kB JS has downloaded and been parsed. Fixes: §3 (compression and caching) and §4 (a small entry chunk). An optional static shell in `index.html` (the h1 plus an unstyled search input inside `#root`) would paint before JS, and `createRoot` replaces it.
- On `/c/:ticker`, LCP waits on `/api/companies/{t}` ("first load can take a few seconds", `Pages.tsx:51`). The frontend cannot fix this cold path. Prefetching on hover (§7) hides it for warm navigations.

### 5.5 CLS

- When `ValuationSummary`, `ForecastTable`, and `ReverseDcfCard` arrive, they push `SensitivityHeatmap` down. The "Computing…" placeholder is about 100 px tall (`Pages.tsx:106`). Reserve the space with a skeleton that has `min-block-size` per card.
- `HistChart` switches between `height: 190` and `height: 0` (`Relative.tsx:186-187`). That is fine on first render, but keep the placeholder the same height.
- The `TV xx%` badge appears conditionally inside `.tile` (`Results.tsx:33`). Reserve its slot with `visibility: hidden` so the tile does not reflow.
- One-frame glitch: going from `/c/AAPL` to `/c/MSFT` renders `AssumptionPanel` with AAPL's assumptions and MSFT's limits for one painted frame, because `init` runs in `useEffect` (`Pages.tsx:64`) and the panel does not gate on `live`. Gate it on `live`, or call `init` in a layout effect.

## 6. Client-side work: scheduler.yield, workers

There is currently **no main-thread computation over 50 ms**. The engine, Monte Carlo, and sensitivity all run on the server. The main-thread costs are React render fan-out and ECharts layout (§5). The "Main Thread Task Slicing Heuristic" in performance/performance.md (<50 ms sync, 50–250 ms yield, >250 ms worker) therefore points to **no worker today**.

Where these tools would apply:
- `scheduler.yield()` (performance/break-up-long-tasks.md, Limited availability, so use the `setTimeout` fallback). Use it if peer tables or the forecast grow into hundreds of rows rendered at once. React's own scheduling usually covers this, so prefer `startTransition`/`useDeferredValue` in React code.
- `scheduler.postTask({priority:'background'})` (performance/schedule-tasks-by-priority.md). Use it for the idle prefetch in §7 and for dev-only INP logging.
- **Web Worker (research, P3).** A TypeScript port of `dcf_core` in a worker would give *instant local previews* while dragging (the server stays authoritative and confirms 150 ms later), and it would be required for a true offline mode (§13). The cost is two engine implementations to keep in parity. Golden tests against the Python engine would be mandatory. `bounds.ts:4-9` already duplicates a small part of the WACC formula, which shows the drift risk.

## 7. Navigation: prefetch, speculation rules, view transitions, tabs in the URL

**Speculation rules: do not use them.** performance/improve-next-page-load-performance.md says: "DO NOT use speculation rules on Single Page Applications". Mosa is a client-routed SPA. The SPA equivalent is:

- On `pointerenter`/`focus` of a search hit or recent chip (`Pages.tsx:33,36`), call `qc.prefetchQuery({ queryKey: ['company', t], queryFn: ... })` and `import('./pages/CompanyPage')`. Use `fetch(..., { priority: 'low' })` for the prefetch (performance/deprioritize-background-fetches.md, Baseline newly available 2024-10-29; unsupported browsers ignore it).
- While the Search page is idle, run `import('./pages/CompanyPage')` in `scheduler.postTask(..., {priority:'background'})` with a `setTimeout` fallback.

**Tabs belong in the URL.** Today `const [tab, setTab] = useState('dcf')` (`Pages.tsx:62`) means `/c/AAPL` always opens on DCF, the Monte Carlo view cannot be linked, and Back leaves the company. Use the route `/c/:ticker/:tab?` (`overview|dcf|mc|rel`) and `navigate(..., { replace: true })` for tab changes. This also lays the groundwork for the "shareable read-only URL" item in the ideas doc. Assumption overrides could later be encoded in `?a=`, as deflate-raw via `CompressionStream` plus base64url (Baseline widely available).

**View transitions** (ui-behaviors/same-document-transitions.md, Baseline newly available 2025-10-14):
- Route Search → Company: react-router's `viewTransition` option on `<Link>`/`navigate` wraps the update in `document.startViewTransition`.
- Tab switch: `document.startViewTransition(() => flushSync(() => setTab(k)))`, guarded by feature detection and `prefers-reduced-motion`. Use `view-transition-name: company-head` so the header stays put while the panel cross-fades.
- **Mandatory** per the guide: move focus to the new panel heading after `transition.finished`.
- performance/faster-spa-view-transitions.md: keep visited tab panels mounted with `content-visibility: hidden` instead of unmounting them (`Pages.tsx:93-116` unmounts today). Re-opening DCF then skips re-initialising about 25 sliders and 2 ECharts instances. With 4 tabs, no eviction policy is needed. Caveat: hidden ECharts instances must skip `resize()` while their size is 0×0.

## 8. Accessibility

### 8.1 Tabs (ui-components/tabs.md)
`Pages.tsx:87-91`:
- `role="tab"` buttons have no `aria-controls`, and the panels have no `role="tabpanel"`/`aria-labelledby`.
- There is no arrow-key navigation, and every tab is a separate Tab stop (it should be a roving `tabindex`).
- The selected state is shown by **colour alone** (`index.css:24`, accent background). The guide says: "Do not indicate the selected tab with color alone (WCAG 1.4.1). Add a shape, such as an underline". This also breaks in forced-colours mode.
- The guide's rule for *selection by activation*: "Showing the panel is not instant … Selecting a tab has side effects: it changes the URL". The Monte Carlo tab starts a server simulation on mount (`MonteCarlo.tsx:221-225`) and the tabs will change the URL (§7), so use manual activation (Enter/Space) with arrow keys moving focus only.
- The disabled "Financials" tab explains itself only through `title`. Replace that with visible "(soon)" text.

### 8.2 Live regions and errors (accessibility/accessibility.md §8, accessibility/accessible-error-announcement.md, forms/forms.md §2/§4)
- A single 422 can announce the same message **three times, assertively**: the per-field `role="alert"` (`SliderField.tsx:54`), the panel-level `role="alert"` (`AssumptionPanel.tsx:93`), and the results banner `role="alert"` (`Pages.tsx:104`). The guide says: "Don't make each error message a live region: a live region that is shown, rather than changed, isn't announced reliably". It also says to use `assertive` only for critical updates.
- The number input never gets `aria-invalid` or `aria-describedby` pointing at its error (`SliderField.tsx:42-45`).
- `.tile aria-live="polite"` (`Results.tsx:29`) re-announces the whole tile (DCF value, upside, margin of safety, and possibly a TV badge) on every response. When the user holds an arrow key on a slider, these announcements queue behind the slider's own value read-outs. The guide says: "Debounce frequently-changing regions … Delay slightly when other announcements may collide".

**Design:** add one `<Announcer>` at the app root with one polite and one assertive region, exposed through a `useAnnounce()` hook.

```ts
// announce the settled result once, ~800 ms after the last assumption change, only if the text changed
announce(`DCF value ${fmtUsd(v)}, ${fmtSignedPct(up)} vs price`, { politeness: 'polite', debounceMs: 800 })
```
Per-field errors become plain text linked by `aria-describedby`, with `aria-invalid="true"`. Server errors can feed `input.setCustomValidity(msg)` so the CSS can use `.field:has(:invalid)` (css/style-parent-with-has.md) instead of the `has-error` class. Monte Carlo completion ("Simulation done: P(value > price) 62%") goes through the same announcer. MC currently announces nothing on success.

### 8.3 Charts (accessibility/accessibility.md "Complex images and charts")
- **Keyboard bug:** the sensitivity heatmap's "click a cell to apply" (`SensitivityHeatmap.tsx:44-48`, `Pages.tsx:71-76`) works only with a pointer on a canvas. Keyboard and screen-reader users cannot use it.
- **Design:** replace the ECharts heatmap with a semantic `<table>` (63 cells) whose cells are `<button>`s. Give each button an accessible name like "WACC 8.5%, g 2.5%: $187 (+12%)", and colour it with `background: color-mix(in oklch, var(--pos) calc(var(--u) * 100%), var(--surface))`, where `--u` is set per cell. This gains keyboard access, text scaling, crisp text, find-in-page, and less JavaScript, because `HeatmapChart` and `VisualMapComponent` leave the bundle.
  ```
  g \ WACC   7.5%   8.0%  [8.5%]   9.0%   9.5%
  3.0%      $241   $214   $192    $173   $157
  2.5%      $221   $199  [$187]   $163   $149     ← [ ] = base cell (2px outline, not colour)
  ```
- The other charts are `role="img"` with an `aria-label` (good). Add a `<details><summary>Data table</summary>` alternative for the price-vs-value chart (bear/base/bull/live) and the football field (rows already exist in `fieldRows`).

### 8.4 Document structure (accessibility/accessibility.md §1, §4)
- `CompanyPage` has no `<main>` (`Pages.tsx:49` is a `div.shell`), while `SearchPage` has one.
- `document.title` is always "Mosa" (`index.html:7`). React 19 hoists `<title>` from components, so use `<title>{T} · {tabLabel} · Mosa</title>`.
- No focus management on route change: move focus to the company `<h1>` once it loads.

### 8.5 Text scaling (accessibility/respect-os-text-scale.md)
- `index.css:5` sets `:root { font-size: 15px }`, which violates "DO NOT Override the Root Font Size". Remove it and use `body { font-size: .9375rem }` only if the design really needs 15 px.
- Breakpoints use px (`@media (max-width: 1099px)`, `index.css:64,134,153`). Switch to em (`68.75em`) or container queries (§10).
- `.growth-path { font-size: 12px }` (`index.css:155`) and the `.tip` sizing (16 px box, 14 px line-height, `index.css:81`) clip at 200%.
- ECharts `fontSize: 11` (all charts) and `grid.left: 200` (`MonteCarlo.tsx:175`) ignore user scaling. Derive them from `parseFloat(getComputedStyle(document.documentElement).fontSize)` in the shared theme reader.
- Add `<meta name="text-scale" content="scale">` (Limited availability, harmless) *after* the fixes above.
- forms/forms.md §5 recommends form controls at `font-size: max(1rem, 1em)`. With a 15 px root, `.num` inputs are 15 px (and `.mc-grid` inputs about 12 px), so **iOS Safari zooms the page on focus** of every number input.

### 8.6 Colour and contrast (visual-design/color.md)
These ratios were computed from the tokens in `index.css:2-13`:

| Pair | Ratio | Requirement | Where |
|---|---|---|---|
| `--pos` #2f8f5b on `--surface` #fff (light) | **4.04** | 4.5 (normal text) | upside %, `.pos` cells, reverse-DCF ▲ |
| `--warn` #b7791f on `--warn-bg` #fbf0d9 | **3.22** | 4.5 | `.badge.warn` (TV badge, D&A flags) |
| `--muted` at `.stale` opacity .6 (light) | **2.36** | 4.5 | every dimmed result while recomputing |
| `--border` #dedbd2 vs `--surface` (input borders) | **1.38** | 3.0 (non-text) | `.num`, `.peer-add input`, `select` |

**Forced colours:** the toggle state (`.toggle input { opacity:0 }` and `label.on` background, `index.css:87-88`), the selected tab, the "changed from default" dot (`.dot`, background only, `aria-hidden`, `SliderField.tsx:40`), and the TV bar fill (`index.css:97`) all disappear. Fixes: a border or underline shape for selected states, `forced-color-adjust` only on the bar, and an `sr-only` "(modified)" text next to changed fields. That text is also a missing piece of information for screen-reader users today.

**Stale dimming:** use `filter: saturate(.3)` plus a "Updating…" pill instead of `opacity: .6`, so text keeps its contrast.

**Motion:** `.spinner` animates unconditionally (`index.css:37-38`). Per ui-behaviors/motion.md and ui-components/spinner.md, slow it down or replace it with a pulsing opacity under `prefers-reduced-motion: reduce`.

## 9. Forms and numeric inputs

| # | Finding | Location | Guide |
|---|---|---|---|
| F1 | **Bug:** the MC "Draws" input clamps on every keystroke (`Math.max(500, …)`). Select all and type `2000`: the first keystroke `2` becomes `500`, so 2000 can never be typed. | `MonteCarlo.tsx:243` | forms/forms.md §4 ("validate on blur … clear errors on input") |
| F2 | **Bug:** the growth-path inputs coerce partial input to 0 (`+e.target.value \|\| 0`). Typing `-` (the start of a negative growth rate) or clearing the field writes 0% into the store and fires a valuation, and React's number-input handling then shows `0`. | `AssumptionPanel.tsx:101-102` | forms/validate-input-after-interaction.md |
| F3 | `inputMode="decimal"` gives iOS a keypad with **no minus key**. Negative terminal growth (limit −2%) and negative revenue growth can then only be set with the slider. | `SliderField.tsx:42`, `MonteCarlo.tsx:17` | forms/forms.md §3 ("use `inputmode`…") |
| F4 | The range sliders expose raw fractions to assistive technology (a 12.3% growth is read as "0.123"). There is no `aria-valuetext`. | `SliderField.tsx:50`, `MonteCarlo.tsx:68`, `Relative.tsx:58` | forms/slider.md ("update `aria-valuetext` when changed") |
| F5 | The search form is a bare `<form>` with a hit list. It should be wrapped in `<search>`, given combobox semantics (`role=combobox`, `aria-controls`, `aria-activedescendant`, Up/Down through hits), and announce the result count through the polite announcer. | `Pages.tsx:28-35` | forms/forms.md §1 ("wrap search forms … in a `<search>` element") |
| F6 | `autoFocus` on the search input is acceptable on a single-purpose page. Keep it. | `Pages.tsx:29` | – |

Shared fix for F1–F3: one `NumberField` primitive that keeps a local text draft and commits a parsed, clamped value on `blur`/Enter, plus a debounced commit while typing (the pattern `SliderField` already half-implements with `txt`). It uses `type="text" inputmode="decimal"` with `pattern="-?[0-9]*[.,]?[0-9]*"` and a visible ± toggle button for signed fields. That avoids iOS's missing minus and the wheel-scroll-changes-value problem of `type=number`. `aria-invalid` and `aria-describedby` follow §8.2.

## 10. Modern CSS

| Feature | Status | Mosa use |
|---|---|---|
| **Container queries (size)** (css/size-aware-styling.md, css/fluid-scaling.md) | Widely available 2023 | Make `.results`, `.panel`, and `.card` containers. `.mc-cards` (`index.css:124`, 4 columns), `.rel-top`, `.company-head`, and `.forecast` should respond to *their column*, not the 1099 px viewport. Example: `.mc-cards` goes to 2 columns when its container is under 40rem, regardless of window width. This also fixes the text-scale breakpoint issue in §8.5. |
| **`:has()`** (css/style-parent-with-has.md) | Widely available | `.toggle label:has(input:checked)` replaces the `className={value === v ? 'on' : ''}` logic (`AssumptionPanel.tsx:46`). `.field:has(:invalid)` replaces `has-error`. `.dcf:has(.panel[open])` is possible later for a collapsible panel. |
| **`light-dark()`** (ui-atoms/component-specific-light-dark-theme.md) | Newly available 2024-05 | Collapse the duplicated token block (`index.css:2-13`) into `--surface: light-dark(#fff, #1c2024)`. **Catch:** `theme.ts:13-15` reads tokens with `getPropertyValue('--x')`, which returns the *unresolved* `light-dark(...)` string, and ECharts' canvas cannot parse it. Resolve through a hidden probe element (`probe.style.color = 'var(--x)'` then `getComputedStyle(probe).color`). Do not register tokens as `<color>` with `@property`; the same guide warns against it. |
| **`color-mix(in oklch, …)`** (visual-design/color.md) | Widely available | Derive `--pos-bg`/`--neg-bg`/`--warn-bg` as `color-mix(in oklch, var(--pos) 14%, var(--surface))` instead of six hand-picked hexes. `index.css:105,129` already use `color-mix(in srgb …)`; switch to `oklch` for even tints. Use it for the heatmap cell scale in §8.3. Follow the guide: "DO NOT just adjust the lightness channel" with relative colour syntax. |
| **`color-scheme` meta** (visual-design/dark-mode.md) | Widely available | **Missing:** `<meta name="color-scheme" content="light dark">` in `index.html`. It is MANDATORY in the guide to avoid a white flash before CSS loads in dark mode. Also add `<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#14171a">` and a light counterpart (visual-design/browser-ui-theming.md). |
| **Dark-mode toggle** (ui-components/dark-mode-toggle.md) | – | Optional. If it is added, drive it through `<meta name="color-scheme">`, and `useChartTheme` must listen to that change too, not only `matchMedia` (`theme.ts:20-24`). |
| **`@property`** | Newly available 2024-07 | Small, targeted use: register `--tv-share` as `<percentage>` so the TV bar (`Results.tsx:63`) animates `inline-size` smoothly between valuations, and register the scroll-fade custom properties if the §10 scroll affordance is added (MANDATORY per ui-components/tabs.md). Not for colour tokens (see above). |
| **Scroll affordance** (ui-atoms/scrollability-affordance-hints.md) | Limited availability | `.scroll` wrappers around the forecast and peer tables (`Results.tsx:95`, `Relative.tsx:133,227`) give no cue that they scroll horizontally. Add a scroll-state shadow as progressive enhancement, with a background-attachment shadow fallback. |
| **Sticky "live value" bar on narrow screens** (ui-atoms/state-aware-sticky-headers.md) | sticky: widely; scroll-state: Limited | Under 1099 px the panel stacks *above* the results (`index.css:64-65`), so on a phone the user cannot see the value change while dragging a slider. That defeats the core loop. Add a compact `position: sticky; inset-block-end: 0` bar with DCF value, upside, and MoS, visible only when `.dcf` is single-column (container query). Optionally use `scroll-state(stuck)` to add a shadow. |
| **`dvh`** | Widely available | `.panel { max-height: calc(100vh - 16px) }` (`index.css:59`) should be `100dvh` so mobile URL bars do not clip the panel. |
| **View transitions** | Newly available 2025-10 | See §7. |
| **Anchor positioning** | Limited availability | Used for tooltips (§11) and optionally for the tab underline (ui-behaviors/anchor-positioning-tab-underline.md), with a static `border-block-end` fallback that also satisfies the "not colour alone" rule. |

## 11. Popover, dialog, tooltips

**Provenance "i" tooltips** (`SliderField.tsx:39`, CSS `index.css:81-82`) are a CSS `::after { content: attr(data-tip) }` bubble on a `tabindex=0 role="note"` span. Problems:
- They cannot be dismissed with Escape (WCAG 1.4.13; ui-behaviors/interest-triggered-tooltips.md).
- The text lives in generated content (accessibility/accessible-generated-content.md: "DON'T use `content` to convey meaningful text"). The `aria-label` duplicates it, so assistive technology does get it.
- The 220 px bubble at `left: 20px` overflows the 340 px `.panel`. That panel has `overflow-y: auto` (`index.css:59`), which forces `overflow-x` to clip as well, so the bubble is cut off or scrolls the panel sideways.

**Design (toggletip pattern from the guide):**
```html
<button type="button" class="tip" popovertarget="tip-wacc" popovertargetaction="show"
        interestfor="tip-wacc" aria-label="Source of Beta">i</button>
<div id="tip-wacc" popover="hint">Beta: 5y weekly regression vs SPY, Blume-adjusted.</div>
```
- Popover is Baseline newly available (2025-01). The top layer escapes `.panel`'s overflow clip.
- `interestfor` (hover/focus to open) has Limited availability. Feature-detect `HTMLButtonElement.prototype.interestForElement`. Without it, click/Enter still works through `popovertarget`.
- Position with anchor positioning (`position-area: block-end span-inline-end; position-try-fallbacks: flip-block`) and fall back to a fixed placement under the button.
- In React 19, pass the new attributes through a typed spread (`{...({ interestfor: id } as Record<string, string>)}`). The project rule is to never use `any`.

**`<dialog>` candidates** (ui-components/dialog.md). The current UI needs none. Upcoming candidates:
- (a) The peer-set editor (`Relative.tsx:244-259`) as a *non-modal* side panel. Per the guide's Rule 2, the user keeps reading the multiples table while editing, so use `show()` and a visible close button, not `showModal()`.
- (b) A future "save snapshot / share link" confirmation as a modal `showModal()` with `closedby="any"`.
- (c) On narrow screens, Assumptions as a bottom sheet. This competes with the sticky value bar in §10. Prototype both.

**Toasts** (ui-components/persistent-toast-notifications.md). For "Peers saved" and "Simulation finished", use `popover="manual"` inside one `role="region" aria-label="Notifications"` container rather than adding more inline `role="status"` spans (`Relative.tsx:255`).

## 12. Security headers and DOM sinks

security/security.md Phases 1 and 3. Mosa has no cookies or auth, so the relevant risks are XSS hygiene, clickjacking, and the unauthenticated `0.0.0.0` bind (already known).

**Response headers** (production static mount only; Vite dev needs inline HMR scripts):
```
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; style-src-attr 'unsafe-inline';
  img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
```
- `script-src 'self'` is sufficient because the built `index.html` has **no inline scripts**. The guide's hash/`strict-dynamic` form is the upgrade path if an inline bootstrap is added (for example the static shell in §5.4).
- `style-src-attr 'unsafe-inline'` is needed because ECharts tooltips inject HTML containing `style="…"` markup. React `style={{}}` goes through CSSOM and is not blocked.
- **`/docs` and `/redoc`** load Swagger UI from a CDN with inline scripts. Exempt those paths from the CSP or set `docs_url=None` in production.
- **Trusted Types** (security/trusted-types.md, newly available 2026-02). Ship `require-trusted-types-for 'script'` as **Report-Only** first, because ECharts writes tooltip `innerHTML`. Then either set `tooltip.renderMode: 'richText'` (canvas-drawn, no HTML sink) or route formatters through a sanitising policy (`setHTML` where available). Tooltip formatters today interpolate server strings into HTML: the football-field labels and tornado variable names (`Relative.tsx:89`, `MonteCarlo.tsx:178`). The data is first-party, but the sink is real.
- **Fetch Metadata guard** (security/security.md §3.7). Reject `/api/*` requests whose `Sec-Fetch-Site` is `cross-site`, and send `Vary: Sec-Fetch-Site`. The reason: any web page the user visits can trigger a `GET /api/companies/X/relative?dcf_weight=…` with `<img src>` against `localhost:8000`. That costs about 10 s of peer computation per uncached call and spends the user's SEC EDGAR rate budget under their User-Agent. Add `TrustedHostMiddleware` against DNS rebinding as well.

## 13. PWA and offline

The guides don't ask for this. It is a product decision, offered as an option.

**Hard constraint:** service workers require a secure context. `dev.sh` serves `http://0.0.0.0:8000`, and from another LAN device (`http://192.168.x.y:8000`) **no service worker can register**. Offline mode therefore needs `localhost` or HTTPS (Caddy or Tailscale certificates). Document this before building.

**Design (performance/performance.md "Service Workers & Caching Strategies", pwa/install-web-app.md):**
| Resource | Strategy |
|---|---|
| `assets/*` (hashed) | Precache plus CacheFirst |
| `/` and client routes (`index.html`) | NetworkFirst with a 3 s timeout, then cache |
| `GET /api/companies/{t}`, `/api/tickers/search` | StaleWhileRevalidate, max 50 entries, 7 days |
| `POST /valuation`, `/sensitivity`, `/montecarlo` | **Not SW-cacheable** (the guide says "DON'T cache POST requests"). Instead, persist TanStack Query's cache for these keys to IndexedDB (`persistQueryClient` with an IndexedDB storage adapter), keeping the last valuation per ticker and assumption hash. |

- Offline UX: a banner "Offline. Showing your last valuation of AAPL from 2026-11-18 (price $231.40)", with sliders disabled because the server engine is needed. §6's worker engine would lift that.
- Manifest: `name`, `short_name: "Mosa"`, maskable icons, `display: standalone`, `start_url: "/"`. Replace the Vite default favicon (`web/public/favicon.svg` is the purple Vite logo) and delete the unused `web/public/icons.svg`.
- Install: the `<install>` element or `navigator.install()` is Limited availability. Fall back to the browser's own install UI. No custom `beforeinstallprompt` UI is needed for a single user.
- Call `navigator.storage.persist()` after the first successful valuation so the IndexedDB cache is not evicted.

## 14. Phases and priorities

| Phase | Items | Priority | Effort |
|---|---|---|---|
| **0 · Serving (days)** | §3 caching, gzip, SPA fallback with `api/` guard · §12 security headers and Fetch Metadata guard · `index.html` metas (`color-scheme`, `theme-color`, description) | P1 | S |
| **1 · Bundle and INP (~2 wks)** | §4 route/tab lazy plus per-chart registration plus budget · §5.2 selectors, memo, incremental charts, theme reader, INP logging · §5.3 client-side blend · §7 prefetch on hover · §9 F1/F2 bugs | P1–P2 | M |
| **2 · Accessibility (~2 wks)** | §8.3 heatmap as table · §8.1 tabs plus URL routing · §8.2 announcer and error linkage · §8.5 text scale · §8.6 contrast and forced colours · §9 F3–F5 · §11 popover toggletips | P1–P2 | M |
| **3 · Modern CSS and offline (multi-week)** | §10 `light-dark`/`color-mix` tokens, container queries, sticky value bar · §7 view transitions plus kept-alive panels · §13 PWA (after deciding HTTPS) | P2–P3 | M–L |
| **Research** | §6 TypeScript engine in a worker for instant previews and offline compute | P3 | L |

Dependencies:
- §8.3 (heatmap table) before §4 step 3, which removes Heatmap and VisualMap from the bundle.
- §7 (tabs in URL) before view transitions on tabs.
- §10's theme reader before any `light-dark()` migration.
- §3 caching before §13, so the SW and HTTP caches agree.

## 15. Explicitly not recommended
- **Speculation rules**: not for SPAs (performance/improve-next-page-load-performance.md). Use query and chunk prefetch instead.
- **Web Workers for current code**: nothing on the main thread exceeds 50 ms (§6).
- **`fetchpriority="high"` on the entry script**: there is only one render-blocking script, so the browser's default heuristic is already correct (performance/optimize-script-priority.md).
- **`content-visibility: auto` on above-the-fold cards or the sticky panel**: the guide says this delays first render.
- **Replacing ECharts wholesale**: modular imports plus lazy loading recover most of the cost. Only the heatmap moves to HTML, for accessibility reasons.
