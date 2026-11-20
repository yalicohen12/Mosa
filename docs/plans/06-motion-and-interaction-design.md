# 06 · Motion and interaction design

> **Tracking issue:** [#204](https://github.com/yalicohen12/Mosa/issues/204) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

> Status: proposal (planning). Owner: frontend. Lens: Apple Human Interface approach (fluid interfaces, WWDC 2018 *Designing Fluid Interfaces*, WWDC 2020 *Details of UI Typography*), applied to Mosa's web UI. Written from code (`web/src/**`); no browser session was used.

## TL;DR

1. Today the slider loop is not live: `useDebouncedValue` (hooks.ts:6-13) is a *trailing* debounce, so during a continuous drag no request is sent until the hand pauses for 150 ms, then the whole results column drops to 60 % opacity (`.stale`, index.css:61). Replace with a **latest-wins, one-in-flight request coalescer** and a **local gradient estimate** so the value moves under the finger on every frame.
2. Every number that changes should **spring from its current on-screen value** (critically damped, response 0.18 s while dragging, 0.35 s on discrete jumps), rendered in tabular numerals with a true minus sign, so values glide instead of flicker and never jitter in width.
3. The verdict (DCF value, upside, margin of safety) lives in a header that scrolls away (index.css:47); make it a **translucent sticky "verdict bar"** that condenses on scroll, and give the margin of safety a **gauge with a threshold "detent"** (the haptic analogue).
4. Turn the 25-slider panel into **progressive disclosure**: four key drivers up front, the rest in collapsed groups, provenance in a real popover, and on narrow screens a **bottom sheet with detents** instead of a panel stacked above all results (index.css:65).
5. Use **zero new runtime dependencies** for P0/P1 (a 60-line spring hook + ECharts' own update animation + CSS), and only consider `motion` (~5 kB with `LazyMotion` + `m`) for the sheet in P2. Every motion has a `prefers-reduced-motion` cross-fade fallback.

---

## Contents

- [1. What exists today (audit from code)](#1-what-exists-today)
- [2. Principles we hold Mosa to](#2-principles)
- [3. The live-slider feedback loop](#3-live-slider-loop)
- [4. Number typography](#4-number-typography)
- [5. Motion system: springs, tokens, library choice](#5-motion-system)
- [6. Charts that move: ECharts update animation](#6-charts-that-move)
- [7. The verdict bar and the margin-of-safety reveal](#7-verdict)
- [8. Progressive disclosure of assumptions](#8-progressive-disclosure)
- [9. Spatial consistency across tabs](#9-tabs)
- [10. Gestures on charts](#10-gestures)
- [11. Materials and depth](#11-materials)
- [12. Feedback analogues (haptic-like)](#12-feedback)
- [13. Keyboard and the ⌘K palette](#13-keyboard)
- [14. Reduced motion, transparency, contrast](#14-accessibility)
- [15. Phasing, priorities, effort](#15-phasing)
- [16. How we will verify it](#16-verification)

---

<a id="1-what-exists-today"></a>
## 1. What exists today (audit from code)

| Area | Code | Observation | Consequence |
|---|---|---|---|
| Request scheduling | `hooks.ts:6-13`, `:31`, `:46` | Trailing debounce 150 ms (valuation) and 300 ms (sensitivity). Timer resets on every `value` change. | A range input fires `input` ~60×/s while dragging, so **no request is sent during the drag**. The value only updates after the user stops. This is the opposite of direct manipulation. |
| Server work per tick | `client.ts:63` always `?reverse=true`; `routes.py:118-120` | Each valuation recomputes 4 reverse-DCF solves (201-point grid each, `reverse.py:52`). | Every drag sample pays for numbers (reverse table) the user is not looking at while dragging. |
| Pending state | `hooks.ts:24-28` `stale = pending \|\| isFetching`; `Pages.tsx:103`; `index.css:60-61` | Whole results column goes to `opacity:.6` with a 150 ms CSS transition. | Flicker on every request; text below WCAG contrast while dimmed; the chart you are reading fades as you touch it. |
| Double dimming | `Pages.tsx:103` + `SensitivityHeatmap.tsx:50` | `.results.stale` contains `.card.stale`. | Opacity compounds to 0.36 on the heatmap while both are pending. |
| Charts | `theme.ts:42` `setOption(option, true)`; every option has `animation: false` | `notMerge: true` throws away the previous series, so ECharts can never morph marks. | Lines, bars and heatmap colours jump; there is no continuity between the old and new value. |
| Verdict location | `Results.tsx:10-37`, `index.css:47` | Header is a normal block; only `.panel` is sticky (`index.css:59`). | Drag a slider in the sticky panel, scroll down to the forecast, and the value you are changing is off screen. |
| Live region | `Results.tsx:29` `aria-live="polite"` on the tile | Re-announces on every response. | During a drag a screen reader queues dozens of announcements. |
| Slider semantics | `SliderField.tsx:49-53` | Native range with raw fractions (`0.085`), no `aria-valuetext`. | VoiceOver reads "0.085" for an 8.5 % WACC. |
| Narrow layouts | `index.css:64-66` | Below 1100 px the panel becomes `position: static` and stays first in the DOM. | On a phone or split-screen laptop the user scrolls past ~25 sliders before seeing any result. |
| Provenance tooltip | `SliderField.tsx:39`, `index.css:81-82` | CSS `::after` bubble, 220 px wide, positioned `left: 20px` inside `.panel` which has `overflow-y: auto` (so `overflow-x` computes to `auto`). | The bubble is clipped or adds a horizontal scrollbar inside the 340 px panel; hover-only on desktop. |
| Tabs | `Pages.tsx:62`, `:87-92` | `useState` tab, not in URL; `role="tablist"` without arrow-key handling, `aria-controls` or `role="tabpanel"`. | No deep link to `/c/AAPL/mc`; back button leaves the company; keyboard users tab through every tab button. |
| Negative numbers | `format.ts:7-8` | `toFixed` emits ASCII hyphen-minus. | `+12.3%` and `-12.3%` differ in width; the upside figure jitters as it crosses zero. |
| Motion preferences | `index.css` (whole file) | No `prefers-reduced-motion`, `prefers-reduced-transparency` or `prefers-contrast` rules. Spinner rotates forever (`index.css:37-38`). | Nothing to fall back to once we add motion. |
| Search | `Pages.tsx:19-38` | Enter picks the first hit; arrow keys do nothing; no global shortcut. | Switching tickers requires navigating back to `/`. |

Already good and to keep: `tabular-nums` on the header tile, bridge, forecast and MC cards; TanStack Query aborts superseded requests through `signal` (`client.ts:63`), which is the network half of interruptibility; `keepPreviousData` so the last good result survives a 422 (`hooks.ts:23-28`).

---

<a id="2-principles"></a>
## 2. Principles we hold Mosa to

Mosa's job is to answer "how wrong can I be?". The interaction should make that question physical: **grab an assumption, feel the value move, feel where the margin of safety snaps from "safe" to "not safe".** Five rules, each mapped to a check in §16:

1. **Response on the first frame.** Pointer-down on a slider shows a change on the same frame (thumb, drag-origin ghost, local estimate). Nothing on the input path waits for the network.
2. **Continuous, not terminal, feedback.** The value moves *during* the drag, not after it.
3. **Animate from the presentation value.** A number that is mid-spring when a new result arrives re-targets from where it is, carrying its velocity. No snapping back to the old target first.
4. **Calm by default, bounce only after momentum.** Critically damped springs for every data change; underdamped only for things the user throws (the mobile sheet).
5. **Restraint.** No confetti. The one "delight" moment is the margin-of-safety verdict, and it is a colour and weight change with a single small pulse, not an animation sequence.

---

<a id="3-live-slider-loop"></a>
## 3. The live-slider feedback loop (P0)

### 3.1 Target timeline for one drag

```
pointerdown        t=0     thumb moves (native), drag-origin ghost appears on track,
                           local estimate ≈ value springs toward estimate (0 network)
pointermove        t+16ms  estimate updated every frame from the gradient (3.3)
first request      t+0ms   sent immediately (leading edge), reverse=false
response 1         t+RTT   true value replaces estimate; spring re-targets from current
...                        one request in flight at a time; latest pending value sent
                           the instant the previous response returns
pointerup          t=end   final request with reverse=true (+ sensitivity grid)
settled                    "≈" badge disappears; reverse table + heatmap update
```

### 3.2 Replace the debounce with a request coalescer

A trailing debounce starves under continuous input. What we want is **leading edge + one in flight + latest wins**: send the first change now, and while a request is in flight remember only the newest value; send it the moment the response lands. Throughput then matches server speed (e.g. 40 ms RTT → ~25 updates/s) and the result never lags more than one round trip behind the hand.

```ts
// web/src/live.ts
import { useEffect, useRef, useState } from 'react'

export type Phase = 'idle' | 'dragging' | 'settling'

/** Leading-edge, one-in-flight, latest-wins gate for a value that feeds a query key.
 *  Returns the value the query should use. `inFlight` comes from the query (isFetching). */
export function useCoalesced<T>(value: T, inFlight: boolean, same: (a: T, b: T) => boolean): T {
  const [sent, setSent] = useState<T>(value)
  const latest = useRef<T>(value)
  latest.current = value
  useEffect(() => {
    if (!inFlight && !same(sent, latest.current)) setSent(latest.current)
  }, [value, inFlight, sent, same])
  return sent
}
```

Notes:

- The query key changes only when `sent` changes, so at most one request is in flight. TanStack Query still aborts a request whose key was superseded (it does so when the observer moves to a new key and the `signal` was consumed), which covers the tab-switch and scenario-click cases.
- `same` compares with a stable key (`JSON.stringify` of `Assumptions` is fine at this size: ~30 numbers).
- Typing in the number box (`SliderField.tsx:30-34`) goes through the same gate; the 150 ms debounce stays only for **text search** (`useTickerSearch`, `hooks.ts:18-21`), where it is correct.
- `useLive` (`hooks.ts:24-28`) is rewritten without the ref-in-render (known oxlint warning) by keeping the last good result in state updated from an effect, or simply by relying on `placeholderData: keepPreviousData` plus `query.data ?? lastGood`.

### 3.3 Hide latency with a local estimate (gradient extrapolation)

Even at 40 ms RTT, the number lags the thumb by 2-3 frames; over a slow tunnel it is hundreds of ms. Two ways to predict locally, cheapest first:

**A. Gradient from the server (recommended).** Add `gradient=true` to the valuation call. The engine already evaluates the DCF as a pure function, so a central finite difference per numeric field is ~2 × 22 extra evaluations, vectorisable with the same `ParamArrays` path `reverse.py` uses.

```jsonc
// POST /api/companies/{t}/valuation?reverse=false&gradient=true  (response excerpt)
{
  "value_per_share": 187.42,
  "gradient": {                // d(value_per_share)/d(field), field units = model units
    "revenue_growth_y1": 412.0,  // +1 pt growth (0.01) ≈ +$4.12
    "ebit_margin_target": 655.0,
    "risk_free": -1720.0,
    "terminal_growth": 2410.0,
    "horizon_years": 3.1
  },
  "curvature": { "terminal_growth": 61000.0 } // optional d2V/dx2 for the convex ones
}
```

Client estimate while dragging field `k` from the last confirmed point `a0`:

```
V_est = V(a0) + g_k · (x − x0) + ½ · c_k · (x − x0)²      (c_k = 0 when not provided)
upside_est = V_est / price − 1
MoS_est    = 1 − price / V_est   (same definition the server uses for margin_of_safety)
```

Second order matters for `terminal_growth` and `wacc`/`risk_free` (Gordon value is convex in `r − g`); for the rest linear is within cents over a slider's typical drag.

**B. Bilinear interpolation from the sensitivity grid (free, WACC and g only).** `SensitivityGrid.values` already holds a 9×7 WACC × terminal-growth surface around the current point. For those two sliders, interpolate the grid and skip the gradient. Use this as the zero-backend first step.

Display rule: while an estimate is shown, prefix the value with a quiet `≈` (muted colour, same width reserved so nothing shifts) and keep the reverse-DCF table and forecast at their last confirmed values (they do not get estimates). When the confirmed value arrives, the spring re-targets from the estimate, usually a sub-cent move, so the hand-off is invisible.

### 3.4 Fast path during drag, full path on release

```ts
// client.ts
export function getValuation(ticker: string, a: Assumptions, opts: { reverse: boolean; gradient: boolean }, signal?: AbortSignal): Promise<ValuationResult>
```

- While `phase === 'dragging'`: `reverse=false&gradient=true`.
- On `pointerup` / `keyup` / number-box blur: one `reverse=true` request plus the sensitivity grid.
- The reverse table and heatmap show a hairline "updating" state (see 3.6) rather than dimming.

Phase detection lives in `SliderField`: `onPointerDown` → `dragging`, `onPointerUp`/`onLostPointerCapture` → `settling`, keyboard arrows → `dragging` with a 400 ms idle timer to `settling`.

### 3.5 Interruptibility

| Interruption | Behaviour |
|---|---|
| User drags again before the response returns | Coalescer drops nothing visible: the in-flight response still updates the spring target (it is a real data point), then the newest value is sent. The spring re-targets from its current position and velocity. |
| User clicks Bear while a drag request is in flight | Scenario change produces a new key; TanStack aborts the old fetch. The value springs from where it is to the Bear estimate (we already know `scenario_values.bear`, `Results.tsx:12`), so the jump starts instantly. |
| User switches tab mid-request | Valuation query stays mounted in `ReadyCompany` (it is not tab-scoped), so it completes; nothing is thrown away. Sensitivity query is disabled off the DCF tab (`Pages.tsx:67`) and aborts. |
| 422 during drag | Keep the last good value, freeze the spring, mark only the offending field (`has-error`), show the estimate badge as "out of range". Do not dim the column. |

### 3.6 Pending indication without dimming

Remove `.stale { opacity:.6 }` from `.results`. Replace with:

- A 2 px **progress hairline** at the bottom edge of the verdict bar, shown only if a request has been pending for more than **180 ms** (most local responses never show it; this avoids the flash-of-loading problem). Indeterminate shimmer, 1.2 s period; reduced motion: static 40 %-opacity bar.
- Secondary cards that are behind (reverse table, heatmap) get `data-pending` which draws the same hairline at the card top and sets `opacity: .85` on **charts only**, never text, after the same 180 ms delay.
- `aria-busy` stays on the results region; the live region announces only the settled value (see §14).

### 3.7 The slider itself

Keep the native `<input type="range">` for semantics, keyboard and pointer capture, and decorate it:

```
 Revenue growth, year 1                          ⓘ  ● [ 12.40 ] %  ↺
 ├────────┬───────────●══════════╪──────────────────────┤
 bear 6%  ▲ drag origin          base 12%          bull 18%
```

- **Scenario ticks**: bear / base / bull values for that field (`defaults.bear|base|bull[field]`, already in the store) drawn as 1 px ticks under the track. Tells the user where they are relative to the canned cases with no extra words.
- **Detent at defaults**: within ±1.2 % of track width of the origin-scenario default or a scenario tick, snap to it (magnetic detent). Visual + feedback per §12. Hold `Alt` to disable snapping.
- **Drag-origin ghost**: a 2 px muted marker at the value at `pointerdown`, plus a delta chip in the verdict bar (`Δ +$4.12`), removed 1.5 s after release.
- **Fine control**: `Shift`+arrow = 10 steps, `Alt`+arrow = 0.1 step; double-click the thumb (or the label) = reset to default, the same as `↺`.
- **Thumb press state**: `:active` scales the thumb to 1.15 with a 100 ms ease-out, instantly on pointer-down.
- `aria-valuetext={show(value, unit)}` so assistive tech reads "8.5 percent".

```css
.field input[type='range']::-webkit-slider-thumb { transition: transform 100ms ease-out; }
.field input[type='range']:active::-webkit-slider-thumb { transform: scale(1.15); }
.field input[type='range']::-moz-range-thumb { transition: transform 100ms ease-out; }
.field input[type='range']:active::-moz-range-thumb { transform: scale(1.15); }
```

---

<a id="4-number-typography"></a>
## 4. Number typography (P0/P1)

Mosa is a numbers product; the numbers need the same care Apple gives SF's figures.

| Rule | Spec | Where |
|---|---|---|
| Tabular figures everywhere a number can change | `font-variant-numeric: tabular-nums` on `:root` for `.num, td, strong, output, .chip, .big, .huge`; or a utility `.tnum` | Missing on `.chip` (header scenario chips), `.wacc-sum`, `.growth-path input`, `.mc-pair output` already has it |
| True minus sign | `−` (U+2212) in `fmtSignedPct`, `fmtBig`, `fmtUsd` negatives; plus sign `+` has the same advance width as U+2212 in SF/Segoe tabular sets | `format.ts:7-8, 14` |
| Optical sizing | `font-optical-sizing: auto` on `:root` (SF Pro and Segoe UI Variable honour it) | `index.css:5` |
| Size-specific tracking | ≥ 28 px: `letter-spacing: -0.022em; line-height: 1.05`; 20-27 px: `-0.012em; 1.15`; body 15 px: `0`; ≤ 12 px: `+0.01em` | `.tile .big` (1.7rem ≈ 25.5 px), `.mc-cards .huge` (2.6rem ≈ 39 px), `.blend-big .big` (2rem) |
| Units recede | `$` and `%` at 0.62em, `font-weight: 500`, muted colour, `vertical-align: 0.32em` for `$` on big numbers only | Verdict bar, MC headline, blend value |
| Reserve width | Big numbers get `min-width: Nch` computed from the widest plausible string (`$9,999.99` → 9ch) so a spring through 99→100 never reflows the header | Verdict bar |
| Thousands separators | `fmtUsd` uses `toFixed` (no grouping). Use a cached `Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })` | `format.ts:9` |
| Canvas labels | ECharts draws on canvas, which ignores `font-variant-numeric`. Set `textStyle.fontFamily` to the same system stack and accept proportional digits in chart labels, or switch heatmap labels to `rich` text with fixed widths. Low priority. | `SensitivityHeatmap.tsx:39` |

```css
:root { font-optical-sizing: auto; }
.tnum, .num, td, .chip strong, .verdict strong { font-variant-numeric: tabular-nums; }
.display-num { font-size: 2.6rem; line-height: 1.05; letter-spacing: -0.022em; font-weight: 650; }
.display-num .unit { font-size: .62em; font-weight: 500; color: var(--muted); letter-spacing: 0; }
```

---

<a id="5-motion-system"></a>
## 5. Motion system: springs, tokens, library choice

### 5.1 Spring tokens (Apple's damping + response, mapped to physics)

Mass `m = 1`, stiffness `k = (2π / response)²`, damping `c = 4π · ζ / response`.

| Token | ζ (damping ratio) | response (s) | k | c | Used for |
|---|---|---|---|---|---|
| `spring.track` | 1.0 | 0.18 | 1218 | 69.8 | Numbers following a drag, chart marks during drag |
| `spring.settle` | 1.0 | 0.35 | 322 | 35.9 | Discrete jumps: scenario click, heatmap cell pick, reset, tab content |
| `spring.reveal` | 1.0 | 0.55 | 130 | 22.8 | Verdict gauge on first load of a ticker |
| `spring.sheet` | 0.82 | 0.32 | 386 | 32.2 | Mobile assumption sheet release after a flick (only momentum-driven motion with overshoot) |
| `spring.press` | 1.0 | 0.12 | 2742 | 104.7 | Pulse on threshold crossing, chip press |

CSS-only chrome (no velocity involved) uses durations: `--dur-fast: 120ms`, `--dur-base: 220ms`, `--ease-out: cubic-bezier(.2,.8,.2,1)`, `--ease-in: cubic-bezier(.8,.2,.8,.2)` (mirror of ease-out, for symmetric exits).

### 5.2 Library decision

| Option | Added gzip | Springs with velocity re-target | Fits ECharts | Verdict |
|---|---|---|---|---|
| **Custom `useSpring` hook (rAF, semi-implicit Euler)** | ~0.6 kB | Yes (we own velocity) | N/A (numbers/DOM) | **Use for numbers and gauges (P0)** |
| ECharts built-in `animationDurationUpdate` / `animationEasingUpdate` | 0 (already bundled) | Interpolates from current displayed state on re-set (merge mode), no velocity | Native | **Use for chart marks (P1)** |
| CSS transitions / `@starting-style` / scroll-driven animations | 0 | No | N/A | **Use for chrome: tabs indicator, popovers, header condense** |
| `motion` (`motion/react`, `LazyMotion` + `m` + `domAnimation`) | ~4.6 kB initial + ~15 kB feature bundle; full `motion` component ~34 kB | Yes, gestures + drag with momentum | No | **Only if P2 bottom sheet is built and Vaul-quality behaviour is wanted** |
| `react-spring` | ~18-20 kB | Yes | No | Not needed; overlaps with custom hook |
| `vaul` (sheet) | ~6 kB + Radix dialog | Yes | No | Alternative to building the sheet on `motion` |

Bundle context: the app is already 940 kB minified (`vite.config.ts:8` hides the warning). The bigger, cheaper win is code-splitting ECharts per tab (Relative and MC charts are not needed on first paint); do that in the same P1 window so motion work is net-negative on bundle size.

### 5.3 The spring hook

```ts
// web/src/motion/spring.ts
export interface SpringConfig { damping: number; response: number }
export const SPRING = {
  track: { damping: 1, response: 0.18 },
  settle: { damping: 1, response: 0.35 },
  reveal: { damping: 1, response: 0.55 },
  sheet: { damping: 0.82, response: 0.32 },
  press: { damping: 1, response: 0.12 },
} as const satisfies Record<string, SpringConfig>

interface State { x: number; v: number }

/** One integration step; mass = 1. */
export function step(s: State, target: number, cfg: SpringConfig, dt: number): State {
  const k = (2 * Math.PI / cfg.response) ** 2
  const c = (4 * Math.PI * cfg.damping) / cfg.response
  const a = -k * (s.x - target) - c * s.v
  const v = s.v + a * dt          // semi-implicit Euler: stable at 1/60 s for these k
  return { x: s.x + v * dt, v }
}

export const atRest = (s: State, target: number, eps: number) =>
  Math.abs(s.x - target) < eps && Math.abs(s.v) < eps * 10
```

```ts
// web/src/motion/useSpringValue.ts
import { useEffect, useRef, useState } from 'react'
import { atRest, step, type SpringConfig } from './spring'
import { usePrefersReducedMotion } from './media'

/** Returns the presentation value. Re-targets from the current x and v, never from the old target. */
export function useSpringValue(target: number | null, cfg: SpringConfig, eps = 0.005): number | null {
  const reduce = usePrefersReducedMotion()
  const [shown, setShown] = useState<number | null>(target)
  const s = useRef<{ x: number; v: number } | null>(target == null ? null : { x: target, v: 0 })
  const raf = useRef<number>(0)

  useEffect(() => {
    if (target == null) { s.current = null; setShown(null); return }
    if (reduce || s.current == null || !Number.isFinite(s.current.x)) {
      s.current = { x: target, v: 0 }; setShown(target); return
    }
    let last = performance.now()
    const tick = (now: number) => {
      const dt = Math.min(0.064, (now - last) / 1000)   // clamp after tab-hidden pauses
      last = now
      const cur = s.current
      if (cur == null) return
      // sub-step to keep the integrator stable for stiff springs on 30 Hz displays
      let next = cur
      for (let i = 0; i < 4; i++) next = step(next, target, cfg, dt / 4)
      s.current = next
      if (atRest(next, target, eps)) { s.current = { x: target, v: 0 }; setShown(target); return }
      setShown(next.x)
      raf.current = requestAnimationFrame(tick)
    }
    cancelAnimationFrame(raf.current)
    raf.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf.current)
  }, [target, cfg, eps, reduce])

  return shown
}
```

- **Velocity is preserved across re-targets** because `s.current.v` survives the effect re-run. That is what removes the "brick wall" when a new server value arrives mid-spring.
- `eps` is in display units: 0.005 for dollars, 0.00005 for fractions.
- Re-render cost: only the `<AnimatedNumber>` leaf re-renders per frame. For the five header numbers this is trivial; for table cells (forecast, bridge) do **not** animate each cell (see 5.4).

```tsx
// web/src/motion/AnimatedNumber.tsx
import { useSpringValue } from './useSpringValue'
import { SPRING, type SpringConfig } from './spring'

interface Props { value: number | null | undefined; format: (n: number) => string; spring?: SpringConfig; className?: string; estimate?: boolean }

export function AnimatedNumber({ value, format, spring = SPRING.settle, className, estimate = false }: Props) {
  const shown = useSpringValue(value ?? null, spring)
  return (
    <span className={`tnum ${className ?? ''}`} data-estimate={estimate || undefined}>
      <span className="approx" aria-hidden="true">≈</span>
      {shown == null ? '–' : format(shown)}
    </span>
  )
}
```

`.approx` occupies its width always and is `visibility: hidden` unless `[data-estimate]`, so the number does not shift when the estimate badge toggles.

### 5.4 What animates and what does not

| Element | Treatment |
|---|---|
| Verdict bar numbers (DCF value, upside, MoS), MC headline (`P(value>price)`, median, P10), blended value | `AnimatedNumber`, `spring.track` while dragging, `spring.settle` otherwise |
| Bridge table, forecast table, reverse table, percentile table | **No per-cell tween** (too many moving digits is noise). Changed cells get a 600 ms background "wash" (`--accent` at 10 % → 0) so the eye can find what moved. Reduced motion: no wash, a 1 px underline for 1 s. |
| TV share bar (`Results.tsx:63`) | `transform: scaleX()` driven by spring (not `width`, which triggers layout) |
| Heatmap colours | ECharts update animation, 220 ms (§6) |
| Scenario chip `aria-pressed` change | 120 ms background cross-fade |

---

<a id="6-charts-that-move"></a>
## 6. Charts that move: ECharts update animation (P1)

ECharts can tween marks from their current rendered state on `setOption` **if** the series identity is stable and we merge rather than replace.

1. `useEChart` (`theme.ts:42`): call `setOption(option, { notMerge: false, replaceMerge: ['series'], lazyUpdate: true })`, give every series an `id`, and use `replaceMerge` only for series whose count changes.
2. Global option fragment, applied by `useEChart`:

```ts
// web/src/charts/motion.ts
import type { EChartsCoreOption } from 'echarts/core'
export const chartMotion = (reduce: boolean, dragging: boolean): EChartsCoreOption => ({
  animation: !reduce,
  animationDuration: 0,                       // no entrance animation on first paint; data is the point
  animationDurationUpdate: dragging ? 90 : 260,
  animationEasingUpdate: 'cubicOut',
  animationThreshold: 4000,                   // MC histogram has ~60 bars; tornado ~8; fine
})
```

3. ECharts interpolates from the current displayed geometry when a new `setOption` lands mid-animation, which gives interruptibility (not velocity continuity, which is acceptable at 90-260 ms).
4. Per chart:
   - **PriceValueChart**: the "Your DCF" `markLine` moves vertically with the value; price series is static data, mark it `animation: false` at the series level so only the line moves. `markArea` bear-bull band animates on scenario change.
   - **SensitivityHeatmap**: colour tween 260 ms on settle; during drag the grid is not refetched (§3.4), so no flicker. Base-cell outline moves with `spring.settle` via a separate `graphic` rect.
   - **Histogram / Tornado (MC)**: on re-run, bars grow from current heights (`animationDurationUpdate: 320`). Keep the price and DCF lines as a separate series with `id` so they slide rather than redraw.
   - **FootballField**: price and blend `markLine` slide when the DCF weight slider moves (`Relative.tsx:58`). The blend weight slider should use the same coalescer (§3.2) instead of the 300 ms debounce in `useRelative` (`hooks.ts:56`), and the blended mid can be estimated locally exactly: `mid = w · dcf.mid + (1 − w) · relative.mid` (both are in the response), so the Relative tab needs **no network round-trip** for the weight slider at all.

---

<a id="7-verdict"></a>
## 7. The verdict bar and the margin-of-safety reveal (P0/P1)

### 7.1 Layout

```
┌───────────────────────────────────────────────────────────────────────────────┐ sticky, translucent
│ AAPL Apple Inc.            Price $228.10   DCF ≈$251.40   Upside +10.2%  ▮▮▮▮▮▮▯▯ │
│ Technology · as of 2026-11-19   Bear $170  Base $244  Bull $318  Blended $244   │
│ ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ │ progress hairline
└───────────────────────────────────────────────────────────────────────────────┘
 condensed (scrollY > 64):
┌───────────────────────────────────────────────────────────────────────────────┐
│ AAPL  $228.10 → $251.40  +10.2%  MoS 9.3%  [ inside the 15% buffer ]          │
└───────────────────────────────────────────────────────────────────────────────┘
```

- Built from `CompanyHeader` (`Results.tsx:10`) + the tab strip, wrapped in `<header class="verdict">` with `position: sticky; top: 0; z-index: 10`.
- Condense with a **scroll-driven animation** (CSS-only, Chromium 115+, Safari 26), with a fallback `IntersectionObserver` sentinel toggling `data-condensed`:

```css
.verdict { position: sticky; top: 0; z-index: 10; }
@supports (animation-timeline: scroll()) {
  .verdict .meta { animation: fold linear both; animation-timeline: scroll(root); animation-range: 0 64px; }
  @keyframes fold { to { opacity: 0; transform: translateY(-6px); height: 0; } }
}
```

(Height animation in scroll-driven keyframes is acceptable because it is scrubbed, not timed; if it janks on low-end machines, swap to `grid-template-rows: 1fr → 0fr`.)

- The `.panel` sticky offset becomes `top: calc(var(--verdict-h) + 8px)`, set from a `ResizeObserver` on the header.

### 7.2 The margin-of-safety gauge

A single horizontal gauge replaces three separate numbers as the primary verdict; numbers stay beside it.

```
  bear        price           base   you          bull
  │            ▼               │     ▲             │
  ├────────────┼───────────────┼─────●─────────────┤
  ░░░░░░░░░░░░░█████████████████████████  ← fill from price to your value
               └──── 15% buffer ────┘ (UP_THRESHOLD, format.ts:18)
```

- Track spans `[min(bear, price) · 0.9, max(bull, price) · 1.1]`.
- Fill runs from the price marker to the value marker; colour from `upsideClass` (`format.ts:20`): `pos` beyond +15 %, `neg` below −15 %, neutral inside. Inside the buffer the fill is hatched (a `repeating-linear-gradient`), which reads as "not enough margin" without relying on colour alone.
- Value marker position is driven by `useSpringValue(value, track|settle)`, applied as `transform: translateX()`.

### 7.3 The reveal (the one delight moment)

On first `ready` for a ticker (not on every change):

1. Frame 0: gauge shows price marker only; value marker sits on the price.
2. The value marker springs to the DCF value with `spring.reveal` (ζ 1, 0.55 s); the fill grows with it; the upside number counts with the same spring (they share one spring instance so they arrive together; harmony rule).
3. On settle, the verdict label cross-fades in (120 ms): **"Margin of safety 9.3 % — inside your 15 % buffer"** or **"… — 24 % below value"**.
4. If the verdict is `pos`, a single `spring.press` pulse on the label (scale 1 → 1.03 → 1). No pulse for `neg`; a warning should not feel like a reward.

Reduced motion: marker placed at the value immediately, label fades in over 150 ms. Shown once per ticker per session (`sessionStorage` key, wrapped in try/catch).

### 7.4 Threshold crossing during a drag (detent)

When the live upside crosses ±15 % (with 0.5 pt hysteresis so it does not chatter at the boundary):

- The fill colour changes on the same frame the value crosses (not after the spring settles).
- The verdict label does a `spring.press` pulse.
- On touch devices that support it, `navigator.vibrate(8)` (Android Chrome). No sound.
- A polite live-region message is queued for when the drag ends: "Upside now above the 15 % margin of safety."

---

<a id="8-progressive-disclosure"></a>
## 8. Progressive disclosure of assumptions (P1/P2)

### 8.1 Desktop panel (≥ 1100 px)

Today: four `<details open>` sections (`AssumptionPanel.tsx:38-40`) with 22 sliders plus toggles, all open.

Proposed order:

```
ASSUMPTIONS                      [Bear][Base][Bull] Custom   Reset
Key drivers                                                    (always open)
  Revenue growth, year 1   ──●──
  EBIT margin, target      ──●──
  WACC                     ──●──   (computed; ⓘ opens the WACC build-up)
  Terminal growth / Exit   ──●──
▸ Growth path (3)          ● 1 changed
▸ Margins & reinvestment (10)
▸ Discount rate build-up (6)
▸ Terminal & timing (2)
```

- The four key drivers are those that dominate the tornado for most tickers and match the reverse-DCF variables (`Results.tsx:119-121`). Order is fixed so muscle memory forms.
- Collapsed groups show a count and a `● n changed` badge (re-use `.dot`). A group auto-opens if any of its fields has an error.
- Group open/close animates height with `grid-template-rows: 0fr → 1fr` over `--dur-base` with `--ease-out`; closing uses the mirrored `--ease-in`. Reduced motion: instant.
- Persist open state per group in `localStorage` (try/catch).

### 8.2 Provenance popover (replaces the CSS `::after` tip)

Use the native **Popover API** (`popover` attribute + `popovertarget`), which renders in the top layer and cannot be clipped by `.panel`'s overflow. Anchor with CSS anchor positioning where supported, fallback to `getBoundingClientRect`.

```tsx
<button type="button" className="tip" popovertarget={`${id}-src`} aria-label={`Source for ${label}`}>i</button>
<div id={`${id}-src`} popover="auto" className="popover" role="note">{provenance}</div>
```

```css
.popover { position-anchor: --tip; inset: auto; top: anchor(bottom); left: anchor(left); margin-top: 6px;
  transform-origin: top left; transition: opacity 120ms ease-out, transform 120ms ease-out, display 120ms allow-discrete, overlay 120ms allow-discrete; }
.popover:popover-open { opacity: 1; transform: scale(1); }
@starting-style { .popover:popover-open { opacity: 0; transform: scale(.96); } }
```

`transform-origin` at the trigger, so it grows out of the "i" (spatial anchoring). Works on tap and keyboard, closes on Escape and outside click.

### 8.3 WACC inspector

The "WACC 9.12 % computed" line (`AssumptionPanel.tsx:115`) becomes a button that opens an inspector popover showing the build-up as a mini equation with live values: `Ke = rf 4.2 % + β 1.12 × ERP 4.5 % + 0 % = 9.24 %` and the debt leg. Editing still happens in the sliders; the inspector is read-only and explains.

### 8.4 Narrow screens (< 1100 px): bottom sheet with detents (P2)

Replace "panel above everything" with a sheet:

```
 detent: peek (88 px)          half (50 vh)                 full (92 vh)
┌──────────────────────┐   ┌──────────────────────┐   ┌──────────────────────┐
│ results…             │   │ results…             │   │ ▔▔▔ (grabber)        │
│                      │   ├──────────────────────┤   │ Key drivers          │
├──────────────────────┤   │ ▔▔▔                  │   │ …all groups…         │
│ ▔▔▔ DCF $251 +10.2%  │   │ Key drivers (4)      │   │                      │
│ Assumptions ▴        │   │                      │   │                      │
└──────────────────────┘   └──────────────────────┘   └──────────────────────┘
```

- Drag the grabber 1:1 with the pointer (pointer capture, grab offset respected).
- On release, project the landing point with Apple's projection `y + (v/1000)·0.998/(1−0.998)` and snap to the nearest detent; animate with `spring.sheet` and the release velocity.
- Rubber-band above `full` and below `peek` with `rubberband(overshoot, dim, 0.55)`.
- No scrim (a parallel, non-modal tool: the user must see the result while dragging a slider). Background content stays interactive at `peek`/`half`.
- Inner scroll: when the sheet is `full` and its content is scrolled to top, a downward drag moves the sheet; otherwise it scrolls content.
- Library: build on `motion` (`LazyMotion` + `m.div` with `drag="y"`, `dragMomentum={false}` and our own projection) or adopt `vaul`. Both are fine; choose `motion` if we also want the shared tab indicator layout animation (§9), otherwise `vaul`.

---

<a id="9-tabs"></a>
## 9. Spatial consistency across tabs (P1)

1. **Tab in the URL**: `/c/:ticker/:tab?` with `overview | dcf | mc | rel`. Back button moves between tabs, links can be shared.
2. **Spatial order** is left-to-right: Overview → DCF → Monte Carlo → Relative. Moving to a tab on the right slides content in **from the right** (12 px translateX + opacity, `--dur-base`, `--ease-out`); moving left enters from the left. Exit uses the mirrored curve. Reduced motion: 150 ms cross-fade only.
3. **Selection indicator** slides between tabs (a single absolutely positioned pill whose `transform` and `width` follow the active tab's `offsetLeft`/`offsetWidth`, `spring.settle`), instead of `background` swaps on each button (`index.css:24`).
4. **Same place, same thing**: DCF and Monte Carlo already share the `.dcf` two-column grid with the left panel. Relative should put its only control (DCF weight, `Relative.tsx:58`) in the same left column position, and Overview should show the verdict gauge large. The verdict bar (§7) is identical on all tabs, so the eye always finds value, price and MoS in the same spot.
5. **ARIA**: `role="tab"` buttons get `id`, `aria-controls`, roving `tabIndex`, Left/Right/Home/End keys; content gets `role="tabpanel"` + `aria-labelledby`. Financials stays visible-but-disabled with `aria-disabled` and a tooltip.
6. **Keep scroll per tab**: store `scrollY` per tab in a ref and restore on return, so switching DCF → MC → DCF returns the user to the forecast row they were reading.

---

<a id="10-gestures"></a>
## 10. Gestures on charts (P2)

All gestures via Pointer Events with `setPointerCapture`, `touch-action` set per chart so page scroll still works.

| Chart | Gesture | Behaviour | Keyboard equivalent |
|---|---|---|---|
| **MC histogram** (`MonteCarlo.tsx:116`) | Scrub (hover / drag / touch-drag, `touch-action: pan-y`) | Vertical cursor at `$x`; area left of the cursor tinted; readout: **"P(value < $210) = 31 %"**, computed client-side from `cumsum(counts)/n` with linear interpolation inside the bin. Snap with a soft detent to price, DCF value and P5/P50/P95 lines. | Focus the chart, Left/Right moves the cursor one bin, Home/End to edges |
| **MC histogram** | Drag the price line | Not allowed (price is a fact). Drag cursor only. | – |
| **Sensitivity heatmap** (`SensitivityHeatmap.tsx`) | Drag across cells (2D pad) | Hover/drag previews: the verdict bar shows the cell's value as an estimate (`≈`); release applies (current click behaviour). Escape during drag cancels and springs back. | Arrow keys move a focus ring between cells; Enter applies |
| **Price vs value** (`PriceValueChart.tsx`) | Horizontal scrub | Crosshair with date, price and "MoS at that date vs today's DCF value". | Left/Right by week |
| **Price vs value** | Pinch / Ctrl+wheel / trackpad pinch | Zoom time range via ECharts `dataZoom` type `inside` (register `DataZoomComponent`, ~12 kB min). Double-click / double-tap resets. Rubber-band at the 5-year edges (ECharts clamps; we add a 120 ms ease-out overscroll offset). | `+` / `−` |
| **Tornado** (`MonteCarlo.tsx:177`) | Tap a bar | Navigates to DCF tab and focuses that variable's slider, with the slider row briefly highlighted (spatial link from cause to control). | Enter on focused bar |
| **Football field** | Scrub | Vertical cursor showing which bars contain `$x`. | Left/Right |

Implementation sketch for the histogram scrub (ECharts gives us pixel→data conversion):

```ts
// web/src/charts/useHistogramScrub.ts
import type { ECharts } from 'echarts/core'
import { useCallback, useState } from 'react'

export interface ScrubState { x: number; cdf: number }

export function cdfAt(edges: readonly number[], counts: readonly number[], n: number, x: number): number {
  if (x <= edges[0]) return 0
  let acc = 0
  for (let i = 0; i < counts.length; i++) {
    const lo = edges[i], hi = edges[i + 1]
    if (x >= hi) { acc += counts[i]; continue }
    return (acc + counts[i] * ((x - lo) / (hi - lo))) / n
  }
  return acc / n
}

export function useHistogramScrub(chart: () => ECharts | null, edges: readonly number[], counts: readonly number[], n: number) {
  const [s, setS] = useState<ScrubState | null>(null)
  const onPointerMove = useCallback((e: PointerEvent) => {
    const c = chart()
    if (!c) return
    const [px] = [e.offsetX]
    const v = c.convertFromPixel({ xAxisIndex: 1 }, px)   // xAxis[1] is the value axis in Histogram
    if (typeof v !== 'number' || !Number.isFinite(v)) return
    setS({ x: v, cdf: cdfAt(edges, counts, n, v) })
  }, [chart, edges, counts, n])
  return { scrub: s, onPointerMove, clear: () => setS(null) }
}
```

Note: tails are clipped at the histogram edges (the UI already says P99 is the right edge, `MonteCarlo.tsx:168`); label the readout "≤ 1 %" / "≥ 99 %" outside the edges rather than 0 / 100.

`useEChart` needs to return the chart instance getter as well as the ref for this; change its signature to `{ ref, chart: () => ECharts | null }`.

---

<a id="11-materials"></a>
## 11. Materials and depth (P1)

| Surface | Material | CSS |
|---|---|---|
| Verdict bar (sticky) | Light material, content scrolls under | `background: color-mix(in srgb, var(--surface) 72%, transparent); backdrop-filter: blur(20px) saturate(170%);` |
| Edge where verdict bar overlaps content | Scroll-edge effect instead of a hard border | `mask-image`-free: a 12 px `::after` gradient from `var(--bg)` at 0.6 → transparent, only when `data-condensed` |
| Assumption panel (desktop) | Solid surface (it is a structural region; translucency would put text over moving charts) | unchanged |
| Bottom sheet (mobile) | Thicker material: stronger blur and deeper shadow than the bar | `backdrop-filter: blur(28px) saturate(180%); box-shadow: 0 -8px 32px rgb(0 0 0 / .18);` |
| Popovers | Opaque `--text` on `--bg` inverse (current tip style), 8 px radius, small shadow | Never stack translucent on translucent |

Vibrancy: text on the translucent bar uses `--text` at full strength and `font-weight` +50 for muted labels (`.verdict .muted { font-weight: 500 }`), since flat grey on blur loses contrast.

Dark mode is already token-driven (`index.css:8-13`), so the `color-mix` approach works in both schemes. Charts re-read tokens on scheme change (`theme.ts:18-27`); add a 200 ms cross-fade on the chart container when that happens to avoid an abrupt brightness jump.

---

<a id="12-feedback"></a>
## 12. Feedback analogues (haptic-like)

The web has no Taptic Engine; we substitute visual micro-events that obey causality, harmony and utility. Only four events get feedback:

| Event | Visual | Optional |
|---|---|---|
| Slider snaps into a detent (default / scenario tick) | Thumb `spring.press` pulse (1 → 1.12 → 1), tick mark brightens for 300 ms | `navigator.vibrate(6)` on coarse pointers |
| Upside crosses ±15 % | Gauge fill colour flips on the same frame; label pulse | `navigator.vibrate(8)` |
| Heatmap cell applied | Cell outline moves to the cell with `spring.settle`; panel sliders for WACC and g animate to new values (their numbers spring) | – |
| MC run completes | Histogram bars grow from previous heights; "P(value > price)" springs | – |

Everything else is silent. All vibration calls are behind `matchMedia('(pointer: coarse)')`, a user toggle in a future settings menu, and `typeof navigator.vibrate === 'function'`.

---

<a id="13-keyboard"></a>
## 13. Keyboard and the ⌘K palette (P1)

### 13.1 Global shortcuts

| Keys | Action |
|---|---|
| `⌘K` / `Ctrl+K`, `/` (outside inputs) | Open palette |
| `1` `2` `3` `4` | Overview / DCF / Monte Carlo / Relative |
| `B` `N` `U` | Bear / Base (Normal) / Bull scenario |
| `R` | Run Monte Carlo (on MC tab) |
| `⌘⇧Backspace` | Reset all assumptions (undoable, see below) |
| `⌘Z` / `⌘⇧Z` | Undo / redo assumption changes (zustand history middleware, 50 steps; coalesce a whole drag into one step) |
| `?` | Shortcut sheet |

Single-letter shortcuts are disabled while focus is in an input.

### 13.2 Palette

```
┌───────────────────────────────────────────────┐
│ 🔍  aap                                        │
├───────────────────────────────────────────────┤
│ TICKERS                                        │
│ ▸ AAPL  Apple Inc.                    ↵ open   │
│   AAP   Advance Auto Parts                     │
│ RECENT                                         │
│   MSFT  NVDA  KO                               │
│ ACTIONS                                        │
│   Go to Monte Carlo                       3    │
│   Apply Bear scenario                     B    │
│   Jump to field: Terminal growth               │
└───────────────────────────────────────────────┘
```

- Native `<dialog>` with `showModal()` (focus trap and Escape for free), ARIA combobox pattern: `role="combobox"` input, `aria-activedescendant`, `role="listbox"` results.
- Ticker results from `useTickerSearch` (`hooks.ts:18`), recents from `localStorage` (`Pages.tsx:15-17`), actions are a static typed list; "Jump to field" opens the group containing that slider and focuses it (§8.1).
- Opening ticker from the palette keeps the current tab (`/c/MSFT/mc` from `/c/AAPL/mc`): spatial consistency across companies.
- Motion: dialog scales from 0.98 and fades in, 160 ms `--ease-out`, origin top-centre; the scrim fades to `rgb(0 0 0 / .25)`; exit mirrored. Reduced motion: opacity only.
- The search page gets the same list keyboard model (Up/Down/Enter), which fixes `Pages.tsx:28` picking only the first hit.

---

<a id="14-accessibility"></a>
## 14. Reduced motion, transparency, contrast

```ts
// web/src/motion/media.ts
import { useSyncExternalStore } from 'react'
const q = (m: string) => (typeof window !== 'undefined' ? window.matchMedia(m) : null)
export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (cb) => { const mq = q(query); mq?.addEventListener('change', cb); return () => mq?.removeEventListener('change', cb) },
    () => q(query)?.matches ?? false,
    () => false,
  )
}
export const usePrefersReducedMotion = () => useMedia('(prefers-reduced-motion: reduce)')
```

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 1ms !important; animation-iteration-count: 1 !important; transition-duration: 1ms !important; scroll-behavior: auto !important; }
  .fade-ok { transition: opacity 150ms ease !important; }  /* opt-in cross-fades still allowed */
  .spinner { animation: none; border-top-color: var(--accent); opacity: .7; }
}
@media (prefers-reduced-transparency: reduce) {
  .verdict, .sheet { background: var(--surface); backdrop-filter: none; }
}
@media (prefers-contrast: more) {
  .verdict, .sheet, .popover { background: var(--surface); border: 1px solid var(--text); }
  .stale, [data-pending] { opacity: 1; }
}
```

Screen readers:

- Remove `aria-live` from the tile (`Results.tsx:29`). Add a single visually-hidden `role="status"` that is updated **only when the phase becomes `idle`** (settled), with "DCF value $251.40, upside 10.2 percent, margin of safety 9.3 percent".
- `aria-valuetext` on every range (`SliderField.tsx`, `MonteCarlo.tsx:68`, `Relative.tsx:58`).
- Charts keep `role="img"` with labels and gain the keyboard equivalents in §10.

---

<a id="15-phasing"></a>
## 15. Phasing, priorities, effort

| Phase | Items | Priority | Effort | Depends on |
|---|---|---|---|---|
| **A. Make it live** | Coalescer replaces debounce (3.2); fast path `reverse=false` during drag (3.4); remove column dimming, add delayed hairline (3.6); fix double dim; `aria-valuetext`; settle-only live region | P0 | S | – |
| **B. Numbers that glide** | `spring.ts`, `useSpringValue`, `AnimatedNumber` (5.3); tabular + true minus + Intl currency (4); reduced-motion CSS (14) | P0 | S | A |
| **C. Verdict** | Sticky translucent verdict bar with condense (7.1, 11); MoS gauge (7.2); reveal (7.3); threshold detent (7.4) | P1 | M | B |
| **D. Predict** | Grid interpolation estimate for WACC/g (3.3 B), then `gradient=true` endpoint + client extrapolation (3.3 A); exact local blend on Relative (6) | P1 | M | A |
| **E. Charts move** | `useEChart` merge mode + ids + `chartMotion` (6); code-split ECharts per tab | P1 | S | B |
| **F. Disclosure** | Key-drivers grouping (8.1); Popover API provenance (8.2); WACC inspector (8.3); slider ticks, detents, origin ghost, fine keys (3.7) | P1 | M | – |
| **G. Navigation** | Tab in URL, ARIA tabs, sliding indicator, directional transitions, per-tab scroll restore (9); ⌘K palette, shortcuts, undo/redo (13) | P1 | M | – |
| **H. Gestures** | Histogram scrub with CDF readout; heatmap 2D pad; price chart scrub and pinch zoom; tornado → slider link (10) | P2 | M | E |
| **I. Mobile sheet** | Bottom sheet with detents, projection, rubber-band (8.4); decide `motion` vs `vaul` | P2 | M | C, F |
| **J. Polish** | Changed-cell wash in tables; theme-switch chart cross-fade; vibration toggle | P3 | S | B |

Bundle budget: phases A-H add **0 runtime dependencies** (≈ 3 kB of our own code). Phase I adds ≤ 20 kB gzip. Phase E's code split should save more than that.

---

<a id="16-verification"></a>
## 16. How we will verify it

| Check | Method | Pass bar |
|---|---|---|
| Live during drag | Vitest + fake timers on `useCoalesced`: 60 changes at 16 ms with a 40 ms mock fetch | ≥ 20 requests sent, never > 1 in flight, last request = last value |
| No dimming | DOM test: `.results` never gets `opacity < 1` during a pending query | – |
| Spring correctness | Unit test `step`: critically damped spring reaches within 0.1 % of target in ≤ 4·response s and never overshoots by > 0.1 % | – |
| Re-target keeps velocity | Unit test: re-target mid-flight, assert `v` unchanged at the boundary frame | – |
| Reduced motion | Test with `matchMedia` mocked to reduce: `useSpringValue` returns target synchronously | – |
| Frame budget | Manual: Chrome Performance panel, drag WACC for 3 s on fixtures (`VITE_USE_FIXTURES=1`); no long tasks > 50 ms, ≥ 55 fps on the verdict bar | – |
| Gradient accuracy | Backend test: for each field, `|V(a+δ) − (V(a) + g·δ)| / V(a) < 0.5 %` for δ = 10 slider steps, on stub data | – |
| Keyboard | Playwright (when free): ⌘K → type → Enter lands on `/c/<T>/<same tab>`; arrows move tabs | – |
| Screen reader | Manual VoiceOver/NVDA: one announcement per settled change; sliders read percentages | – |

Review motion at 0.25× speed (Chrome DevTools Animations panel) before merging any phase, as the *Fluid Interfaces* talk recommends.
