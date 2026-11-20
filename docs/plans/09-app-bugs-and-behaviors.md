# 09 — App bug bash: API layer and frontend behaviour

> **Tracking issue:** [#207](https://github.com/yalicohen12/Mosa/issues/207) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

> Scope: `app/main.py`, `app/api/*.py`, `app/config.py`, `app/engine/schemas.py` (as the API contract), `tests/test_*.py`, all of `web/src`, `docs/architecture/{api,frontend}.md`. Valuation math in `app/engine` is out of scope (separate plan). `app/data/` is missing from git, so data-layer claims below are marked "unverified".
> Method: code reading, `npm --prefix web test` (12/12 pass), `npm --prefix web run lint` (5 known warnings), small Node checks of the formatters. No browser.

## TL;DR

1. **Your edits are easy to lose.** The Bear/Base/Bull value chips in the header wipe all custom assumptions in one click. A background company refetch (stale after 1 h, or on network reconnect) also resets them, because `init` compares object identity. Nothing is in the URL, so Back, reload and sharing all drop state.
2. **Some state goes invalid.** `resetField('horizon_years')` skips the horizon fixups, so a custom growth path or converge-years can no longer match the horizon and the server returns 422. `growth_path` has no per-element bounds on the server. In the Monte Carlo tab, the Draws and Seed inputs clamp on every keystroke and cannot be typed into.
3. **Errors are mislabelled.** A ticker with no financials shows "Unknown ticker". A 503 or 500 on valuation shows "Input rejected". The header keeps showing the last valid DCF value, undimmed, next to inputs the server just rejected.
4. **Some views disagree with each other.** The Relative tab's DCF bar and blended value always use the default scenarios and ignore your custom DCF. "Weight used" flashes while you drag the weight slider. After one successful Apply, the peer editor locks and shows a spinner whenever the weight slider moves.
5. **Plan:** Phase 1 fixes the state-integrity and error bugs (about 1 week). Phase 2 adds URL-encoded state, undo/redo and a dirty summary (about 2 weeks). Phase 3 generates TS types from pydantic response models, with a CI drift check. Issues: tracking issue [#207](https://github.com/yalicohen12/Mosa/issues/207).

---

## 1. Findings: bugs (verified by reading code)

Severity: P0 = wrong numbers shown as right; P1 = lost work, or a broken or misleading flow; P2 = confusing or annoying; P3 = polish.

<a id="b1"></a>
### B1 (P1). Resetting the horizon field yields an invalid state (422)
- **Where:** `web/src/store.ts:43-47` (`resetField`). The fixups live only in `set` (`store.ts:29-40`).
- **Repro:** Open DCF. Tick "Custom growth per year" (path length 10). Set the horizon to 7, so the path is trimmed to 7. Click ↺ on "Forecast horizon". The horizon goes back to 10, the path stays at 7, and the server returns 422 "growth_path length must equal horizon_years". The same happens with `margin_converge_years`: lower the horizon below the default converge years, edit converge, then reset converge.
- **Expected:** a reset runs the same invariants as an edit.
- **Fix:** move the invariants into a pure `normalise(a: Assumptions): Assumptions` (pad or trim `growth_path`, clamp `margin_converge_years`). Call it from `set`, `resetField` and the URL decoder (§3.1). Add unit tests.

<a id="b2"></a>
### B2 (P1). Header scenario chips silently discard custom assumptions
- **Where:** `web/src/components/Results.tsx:23` (chip `onClick={() => applyScenario(k)}`) and `AssumptionPanel.tsx` scenario buttons. `store.ts:41-42` replaces `assumptions` wholesale.
- **Repro:** Edit 5 sliders. Click the "Bull $212" chip in the header, which reads as a value display. All 5 edits are gone and there is no undo.
- **Expected:** a destructive action is either undoable or confirmed.
- **Fix:** take a snapshot before `applyScenario` and show an inline toast, "Bull applied. Undo". See the undo stack in §3.2. Restyle the header chips so they clearly read as buttons ("Apply Bull"), or make them non-interactive and keep switching in the panel only.

<a id="b3"></a>
### B3 (P1). A company refetch resets custom assumptions
- **Where:** `store.ts:25-27` (`init` returns early only if `get().defaults === defaults`, an identity check). `hooks.ts:16` (`staleTime: 3600e3`; TanStack's default `refetchOnReconnect: true` and `refetchOnMount` still apply). `pages/Pages.tsx:64-65`.
- **Repro:** Open `/c/AAPL` and edit. Leave the tab open for more than 1 h. Toggle Wi-Fi, or go to Search and back. The query refetches, returns a new object, and `init` runs `set({... assumptions: {...defaults.base}})`. Edits are lost with no message. Also: AAPL edits → MSFT → Back to AAPL loses the AAPL edits, because the store holds one ticker.
- **Expected:** refetching the same ticker keeps the user's edits. Returning to a ticker restores its draft.
- **Fix:** key `init` on `ticker` plus a content hash of `default_assumptions` (or `as_of`). If only the defaults changed, keep `assumptions` and rebase the "default" dots onto the new defaults. Keep per-ticker drafts in a `Map<string, Draft>` (zustand `persist` to `localStorage`, capped at 20 tickers). Set `refetchOnReconnect: false` for `['company', t]`.

<a id="b4"></a>
### B4 (P1). Search Enter navigates to a stale first hit
- **Where:** `web/src/pages/Pages.tsx:28` (`data?.[0]?.ticker ?? q`), with `useTickerSearch` debounce 200 ms and `keepPreviousData` (`hooks.ts:18-21`).
- **Repro:** Type `MS` and pause for more than 200 ms, so results for "MS" load. Type `FT` and press Enter within 200 ms. `data` still holds the "MS" results, so you land on `/c/MS` (Morgan Stanley) instead of MSFT.
- **Expected:** Enter opens the exact ticker typed, or the top hit for the current text.
- **Fix:** on submit, if `q.trim().toUpperCase()` looks like a ticker (`/^[A-Z][A-Z0-9.-]{0,9}$/`), navigate to it directly. Otherwise use `data[0]` only when the query key matches the current text (`isPlaceholderData === false && d === q.trim()`). If it does not match, wait for the result.

<a id="b5"></a>
### B5 (P1). Error codes are lost: "Unknown ticker" for no-financials, "Input rejected" for outages
- **Where:** `app/api/routes.py:34-36` maps `TickerNotFound` and `NoFinancials` to 404 with a string detail `"<code>: <message>"`. `pages/Pages.tsx:53` treats every 404 as "Unknown ticker". `Pages.tsx:104` prefixes every valuation error with "Input rejected, showing last valid result", including 503 (`EdgarUnavailable` after a TTL rebuild) and 500 (unhandled engine error).
- **Repro:** Open `/c/SPY` (an ETF with no XBRL financials): it shows "Unknown ticker SPY." With the server's FRED/EDGAR access cut after the 1 h TTL, move a slider: it shows "Input rejected…".
- **Fix (API):** return a structured detail, `{"code": "no_financials", "message": "...", "retryable": false}`, and register an exception handler for `DataError`. Keep 404 only for `ticker_not_found`, and use 422 `unsupported_company` for no-financials. **Fix (web):** add `ApiError.code` and switch on it. Use "Input rejected" only for status 422 with a pydantic list detail. For 5xx, show "Server problem: … Retry".

<a id="b6"></a>
### B6 (P1). The header shows a stale DCF value while inputs are rejected
- **Where:** `Pages.tsx:80` passes `val.data` (the last good result, via `useLive` in `hooks.ts:24-27`) to `CompanyHeader`. `Results.tsx:29-32` never dims it. Only the `.results` column gets `.stale`.
- **Repro:** Set terminal growth above the risk-free rate. The panel shows the error, but the header still says "DCF value $187.40, Upside +12%" in full contrast, on every tab.
- **Fix:** pass `stale` and `error` to `CompanyHeader`. While invalid, dim the tile and add a badge, "last valid inputs". When the very first valuation fails there is no "last valid result", so the banner text must not claim one (`Pages.tsx:104`).

<a id="b7"></a>
### B7 (P1, API). `growth_path` elements are unbounded
- **Where:** `app/engine/schemas.py:31` (`growth_path: list[float] | None`). Only the length is checked (lines 64-65). Every scalar growth field is bounded to [-0.30, 0.60] by `LIMITS`.
- **Repro:** POST valuation with `growth_path: [-1.5, ...]` (or type `-150` in a Y1 box). Revenue goes negative and the result is a nonsense value with 200 OK. Large values, e.g. 1e4, are also accepted. Any NaN or inf that reaches JSON becomes a 500, because Starlette serialises with `allow_nan=False`.
- **Fix:** `growth_path: list[Annotated[float, Field(ge=-0.30, le=0.60)]] | None` (or a wider dedicated limit, e.g. [-0.5, 1.0], added to `LIMITS` so the UI receives it). Add `min`/`max` to the per-year inputs. Add API tests.

<a id="b8"></a>
### B8 (P2). Custom growth path: Y1 and final-year sliders are live but have no effect; boxes reject "-" and empty input
- **Where:** `AssumptionPanel.tsx:12-16, 95` render `GROWTH` even when `a.growth_path` is set. `app/engine/dcf.py:66-67` ignores `growth_y1`/`growth_end` when a path exists. The per-year input at `AssumptionPanel.tsx:102` does `(+e.target.value || 0) / 100` on every keystroke.
- **Repro:** Tick the custom path and drag "Revenue growth, year 1": the value does not move, so it looks broken. In a Y box, select all and type `-5`. The first keystroke `-` is parsed as `NaN → 0`, the box shows `0`, and you cannot enter a negative number or clear the box to retype.
- **Fix:** while a path is active, disable the two sliders and add a note, "driven by the per-year path". Reuse SliderField's `txt` draft pattern (commit on a finite parse, revert on blur). Add a small sparkline of the path.

<a id="b9"></a>
### B9 (P2). Slider thumb misrepresents values outside the dynamic bounds; WACC override can start out of range
- **Where:** `SliderField.tsx:51` renders `value={clamp(value, [min, max])}`. `bounds.ts` caps terminal growth at `min(rf, wacc − spread)`. `AssumptionPanel.tsx:116` seeds the override from `result?.wacc ?? 0.09` without clamping to `limits.wacc_override`.
- **Repro:** Lower the risk-free rate to 2% while terminal growth is 2.5%. The terminal-growth thumb jumps to 2.0% while the number box still says 2.5%, and the server returns 422. With beta 0.3 and rf 1%, computed WACC is 2.6%. Ticking "Override WACC" seeds 0.026, below the 0.03 limit, and returns 422.
- **Fix:** when the value is outside the bounds, show the thumb in an error colour and add an inline action, "Clamp to 2.0%". Clamp the override seed to its limits. Optional: an "auto-follow" option that keeps g ≤ min(rf, WACC − 0.5 pt) while you move rf or WACC inputs.

<a id="b10"></a>
### B10 (P2). Monte Carlo async state leaks across runs and tickers
- **Where:** `web/src/mc.ts:46-72`. `MonteCarlo.tsx:223, 240`.
  - In `mcRun`, the `catch` (`mc.ts:69`) and `finally` (`mc.ts:71`) patch `error` and `busy` without checking `useMC.getState().ticker === ticker`. Only the success path checks.
  - The "Reset distributions" button calls `void mcReset(...)`. A 422 there (invalid assumptions) is an unhandled promise rejection, so nothing appears in the UI. Reset also does not set `busy`, so you can click Run while it is still in flight. That run uses the old config, then the reset response replaces it, and the fresh result is immediately marked stale.
- **Repro:** On AAPL's MC tab, click Run (about 1-2 s). Navigate to `/c/MSFT` and open MC: MSFT's first run starts. AAPL's run finishes and its `finally` sets `busy:false`, so the Run button re-enables during MSFT's run. If AAPL failed, MSFT shows "Simulation failed: …" from AAPL. Clicking Run again starts two concurrent requests, and whichever finishes last wins.
- **Fix:** give each run a token: `runId = ++seq`, stored in the store. Ignore any completion (success, error or finally) whose `runId` or `ticker` is not current. Use an `AbortController`, stored per run and aborted on `start()` or a new run. Wrap `mcReset` in the same busy/error handling.

<a id="b11"></a>
### B11 (P2). MC Draws and Seed inputs cannot be typed into
- **Where:** `MonteCarlo.tsx:243-244` clamp and round on every `onChange`.
- **Repro:** Select "10000" in Draws and type `2000`. `"2"` clamps to 500, so the box shows 500, and the next keys give "5000" and "50000". Clearing Seed sets 0, and typing `-` also sets 0.
- **Fix:** use the same draft-text-then-commit-on-blur pattern as `SliderField` (`txt` state), clamping on blur or Enter. Show the valid range as helper text.

<a id="b12"></a>
### B12 (P2). Peer editor locks after a successful Apply; draft drops skipped peers
- **Where:** `components/Relative.tsx:213` sets `busy = m.isPending || (fetching && m.isSuccess)`. `m.isSuccess` stays true for the life of the component. `Relative.tsx:203-208` seed the draft from `r.peers.rows`, the peers that resolved, not the saved override.
- **Repro 1:** Apply a custom peer set, wait for it to finish, then drag the DCF-weight slider. Each weight change refetches `['relative', t, w]`, so `fetching && isSuccess` is true. All chip × buttons, Add and Apply disable, and "Computing peer set… this can take ~10 s" shows on every drag.
- **Repro 2:** Save `[PEP, KDP, XYZ]` where XYZ is skipped (no data). The draft shows only `PEP, KDP`. Removing KDP and applying silently drops XYZ from the saved override too.
- **Fix:** call `m.reset()` in `onSettled` after the invalidated refetch resolves, or track `applying` locally. Seed the draft from `GET /peers` → `override ?? tickers` (endpoint exists, unused by the web app). Show skipped peers in the draft as struck-through chips with their reason.

<a id="b13"></a>
### B13 (P2). DCF-weight slider: "Weight used" flashes, and the weight resets when you leave the tab
- **Where:** `Relative.tsx:60` (`used !== w`). `Relative.tsx:17` (`useState(0.5)` local to a component that unmounts on tab switch).
- **Repro:** Drag the weight from 50% to 70%. For 300 ms of debounce plus the request time, "Weight used: 50% (the other side is unavailable)" shows, even though both sides are available. Switch to DCF and back: the weight is 50% again.
- **Fix:** have the API return `requested_weight` and `effective_weight` (or a `fallback: "dcf_only" | "relative_only" | null` flag), and show the message only when `fallback != null`. Move `w` into the URL (`?w=0.7`, §3.1) or the zustand store.

<a id="b14"></a>
### B14 (P1, product). The Relative blend ignores the user's DCF
- **Where:** `app/api/relative.py:61-62` builds `dcf` from `ctx.payload["scenario_values"]`, the server default bear/base/bull. The frontend never sends assumptions to `/relative`.
- **Repro:** On DCF, cut target margin until "DCF value $95". Open Relative: the DCF bar, the blended value and the football field still use the default $150 base.
- **Expected:** at least, label the bars clearly as "default scenarios". Better, let the blend use the current DCF.
- **Fix:** make it `POST /api/companies/{t}/relative` with body `{dcf_weight, assumptions?: Assumptions}`. Keep GET for compatibility. When assumptions are present, compute `mid = value(base, assumptions)` and keep `low/high` from bear/bull shifted by `(mid − base_default)`, or simply show a separate "Your DCF" tick on the DCF bar and blend on `mid` only. The UI gets a toggle, "Blend uses: default scenarios | my current DCF". The cache key stays per ticker, because the expensive peer and history work is independent of the assumptions.

<a id="b15"></a>
### B15 (P2). Formatting of negatives, zero and large values
Verified with Node:
- `fmtUsd(-5)` → `"$-5.00"` (`format.ts:9`). It should be `"-$5.00"`. Negative values per share occur when equity is negative.
- `fmtM(-0)` → `"-0"`. In the forecast table, `Results.tsx:84-85` (`num(-x.capex)`, `num(-x.delta_nwc)`) print **"-0"** whenever capex or ΔNWC is 0 (common for ΔNWC). `fmtM(-0.3)` → `"(0)"`.
- Chart axes and labels use string templates (`'${value}'` in `PriceValueChart.tsx`, `Relative.tsx:92`, Tornado; `` `$${v}` `` in `MonteCarlo.tsx:145`; the heatmap label `` `$${Math.round(v)}` ``), so negatives print "$-12".
- The football field forces `xAxis.min: 0` (`Relative.tsx:92`), which hides a negative DCF bear bar.
- `fmtBig(999_960)` → `"$1000.0B"`, where `"$1.00T"` is expected (the threshold is applied before rounding).
- `fmtSignedPct(-0.00004)` → `"-0.0%"`.
- **Fix:** add a `signed(n, body)` helper that normalises `-0` and rounds before choosing the sign. Use `fmtUsdAxis` everywhere in ECharts. Let `min` default to `dataMin`-aware (`min: (v) => Math.min(0, v.min)`). Add table-driven tests in `format.test.ts`.

<a id="b16"></a>
### B16 (P2). TS ⇄ pydantic type drift (field-by-field comparison)

| Payload | Field | Server | `web/src/api/types.ts` | Risk |
|---|---|---|---|---|
| `/companies/{t}` `history[]` | `revenue, ebit_margin, fcf, capex_pct, da_pct` | `None` when missing (`routes.py:70-73`) | `number` (`types.ts:122-126`) | Arithmetic on null in future Financials tab |
| `/companies/{t}` | `sector, industry` | from yfinance; likely `None` for some tickers (unverified, `app/data` missing) | `string` | Header prints " ·  · as of" |
| `/companies/{t}` unsupported | `sector, industry, sector_model, as_of, price` | present | absent | Lost info on the unsupported page |
| `ForecastRow` | `discount_period, discount_factor, pv_fcff` | required `float` (`schemas.py:96-98`); the terminal row sends `pv_fcff=0.0` | `number \| null` | UI shows "0" PV for terminal instead of "–" |
| `MCTornadoRow.variable` | `str` | `MCVarName` | Unknown names crash `MC_VARS[k].unit` (Breakeven uses `MC_VARS[k]` without fallback) |
| `MCResult.percentiles` | `dict[str, float]` | 7 fixed keys | OK today, unchecked |
| `/relative` | entire payload | **untyped dict**, no `response_model` | hand-written | No contract at all; `fieldRows` joins on label strings ("P/E (peers)") shared by `app/engine/relative.py:13` and `web/src/relative.ts` |
| `/peers` GET | `{source, tickers, skipped, override}` | untyped | no TS type, unused | — |

**Fix:** add pydantic response models `CompanyReady | CompanyUnsupported` (discriminated on `status`), `RelativeReady | RelativeUnsupported`, `PeersView` and `PeersPut`. Generate `web/src/api/schema.gen.ts` with `openapi-typescript` from `app.openapi()` (a script in `scripts/gen-types.sh`) and re-export it from `types.ts`. In CI, regenerate and run `git diff --exit-code`. Add a `key: MultipleKey` to football-field bars so the UI no longer matches on labels.

<a id="b17"></a>
### B17 (P3, API). Peers and search endpoint hardening
- `GET /companies/{t}/peers` (`relative.py:70-73`) calls `peers.resolve` with no `DataError` handling. A failure there is a 500, unlike `/relative` which maps it (unverified: depends on `app/data/peers.py`).
- `PUT /companies/{t}/peers` (`relative.py:77-84`) does not check that the subject ticker exists or is supported, so it persists overrides for any path string. `PeersBody.tickers` has no length cap at the API level, while the UI caps at 15 (`Relative.tsx:12`).
- `GET /tickers/search` (`routes.py:101`): `limit` is unbounded and accepts negatives (`limit=-1` returns everything but the last row). `q` has no max length.
- There is no `TrustedHostMiddleware`, and `dev.sh` binds 0.0.0.0. A DNS-rebinding page could PUT peers. CORS is absent, which is correct, because same-origin plus the Vite proxy means none is needed. Keep it that way, and add a Host allowlist.
- **Fix:** add `Query(10, ge=1, le=50)`, `max_length=40`, `Field(max_length=15)` on `tickers`, `_ready(t)` before saving peers, `try/except DataError` in `get_peers`, and `TrustedHostMiddleware(allowed_hosts=["localhost","127.0.0.1", *env])`.

<a id="b18"></a>
### B18 (P3, API). Cache stampede and duplicate builds
`routes._get` (`routes.py:80-90`) and `relative_view` (`relative.py:47-58`) rebuild without a lock. Sync endpoints run in the threadpool. When the 1 h TTL expires, the debounced valuation and sensitivity POSTs (fired together) both call `_build`, and `relative._build` re-fetches fundamentals and prices that `_ctx` already holds. **Fix:** use a per-ticker `threading.Lock` (dict of locks guarded by a global lock) with double-checked TTL, and have `relative._build` take `ctx.base`. Combine this with the LRU bound already noted in the brief.

### Smaller UX defects (P3, one issue)
- The "Custom" scenario button is a dead control: it is disabled unless custom, and does nothing when custom (`AssumptionPanel.tsx:90`).
- The default tab is DCF (`Pages.tsx:62`) while Overview is listed first. The tab markup has no `aria-controls`, no `role="tabpanel"`, and no arrow-key roving.
- `document.title` never changes, so tabs and history entries all read the same.
- Recent tickers (`Pages.tsx:15-17, 23`) store tickers only, with no name and no way to remove or clear them. Unsupported tickers are never remembered, so you cannot get back to them.
- The heatmap `pick` (`Pages.tsx:71-76`) silently turns on WACC override, which hides the beta, ERP and other inputs. It should say so: "Applied WACC 8.5% as override (undo)".
- For a ticker that 503s on first load, `retry: false` plus a manual Retry is fine. The loading copy, "first load can take a few seconds", gives no progress indication for the 10 s relative build.

### Checked and fine (no action)
- **Debounced query races:** TanStack keys include the serialized assumptions and requests use `signal`, so a stale response can never overwrite a newer one. `useLive` only remembers data that was valid for some key.
- **Ticker switch:** `ReadyCompany` unmounts while the new company is pending (no `placeholderData` on `useCompany`). The `live` guard (`Pages.tsx:65`) blocks sending AAPL assumptions to MSFT. `useMC.start` resets on a ticker change.
- **CORS:** none configured. That is correct for the same-origin and proxy setup.
- **Pydantic 422 → field errors:** `ApiError.fieldErrors()` maps `loc` correctly, including `growth_path[i]` → `growth_path`.
- **Prod SPA deep links** are already known (brief). The fix belongs with §3.1, because shareable URLs are useless if they 404. Replace `StaticFiles(html=True)` with a mount at `/assets` plus a catch-all `GET /{path:path}` returning `index.html` for non-`/api` paths. Note that tickers contain dots (`/c/BRK.B`), so the fallback must not skip paths with dots. The Vite dev middleware handles that already.

---

## 2. Test gaps

| Area | Missing test | File |
|---|---|---|
| store | `resetField` keeps the growth_path/converge invariants (B1); same-ticker refetch keeps edits (B3) | `web/src/app.test.ts` |
| search | Enter with a stale placeholder goes to the typed ticker (B4) | new `pages.test.tsx` with a mocked client |
| mc | ignore completions from an old ticker or run (B10) | `web/src/mc.test.ts` |
| format | -0, negatives, T/B rounding boundary (B15) | new `format.test.ts` |
| api | `growth_path` element bounds (B7); `NoFinancials` → structured code (B5); peers PUT on an unknown ticker; search `limit` bounds | `tests/test_api.py`, `tests/test_relative_api.py` |
| contract | generated types are up to date (B16) | CI step |

Python API tests currently fail at import because `app/data` is missing (known). They need the fixture data restored before any of the above can run in CI.

---

## 3. Behaviour enhancements

<a id="e1"></a>
### 3.1 URL-encoded state: shareable, bookmarkable, Back works (P1, M)

```
/c/AAPL/dcf?s=bull&a=v1.eJyrVkrOz0vPTEm1UjI0MFHSUcpLzE0F...&w=0.7
       │    │      │                                     └ relative DCF weight
       │    │      └ base64url(deflate(JSON diff vs defaults[s]))
       │    └ origin scenario (bear|base|bull)
       └ tab (overview|dcf|mc|rel) as a path segment
```

- **Routes:** `/c/:ticker/:tab?`, with `dcf` as the default. Tab clicks `navigate(..., { replace: false })`, so Back walks tabs.
- **Diff encoding:** `diff = {k: v for k in Assumptions if a[k] !== defaults[s][k]}`. Keys are shortened through a fixed map (`revenue_growth_y1 → g1`, …) and rates are rounded to 4 dp, which gives about 60-200 chars for typical edits. `v1.` is a version prefix.
- **Decode:** `unknown` → Zod `AssumptionsDiff` schema built from `company.limits` (bounds-checked). Then `normalise()` (B1). Invalid keys are dropped, and a banner says "2 shared values were out of range and were ignored".
- **Write policy:** slider edits `history.replaceState`, debounced 400 ms, so drags do not spam history. Scenario apply, reset and heatmap pick use `push`, so Back undoes them.
- **Precedence on load:** URL `a` > per-ticker local draft (B3) > defaults. A "Copy link" button sits next to Reset.
- **MC config:** optional `mc=` param holding the edited distributions only (diff vs defaults), same encoding.

<a id="e2"></a>
### 3.2 Undo/redo and a destructive-action safety net (P2, S)
- The zustand store gets `past: Assumptions[]` and `future: Assumptions[]` (cap 50). Slider drags are coalesced: one history entry per 500 ms burst, per field.
- Keys: `Ctrl/Cmd+Z` and `Shift+Ctrl/Cmd+Z` when focus is not in a text input. Buttons ↶ ↷ sit in the panel header.
- `applyScenario`, `reset` and heatmap `pick` push a snapshot and show a toast, "Bull applied: 7 custom values replaced. Undo".

<a id="e3"></a>
### 3.3 Dirty summary and per-field reset (P2, S)
Per-field ↺ and the "differs" dot already exist (`SliderField.tsx`). Add:
```
┌ Assumptions ───────────── Custom (from Bull) · 4 changed ▾ ┐
│  Revenue growth Y1   18.0% → 12.0%   ↺                       │
│  Target EBIT margin  31.0% → 28.0%   ↺                       │
│  Terminal growth      2.5% →  2.0%   ↺                       │
│  Mid-year             on   →  off    ↺                       │
│  [Reset all]  [Copy link]                                    │
└──────────────────────────────────────────────────────────────┘
```
- Section headers show counts ("Discount rate · 2"). Booleans and toggles (`mid_year`, `sbc_treatment`, `terminal_method`, `growth_path`) get dirty dots too, which they currently do not.
- Replace the dead "Custom" button (§1 smaller defects) with this label.

<a id="e4"></a>
### 3.4 Keyboard navigation (P2, S)
- Search: ↑/↓ moves through hits (`aria-activedescendant`), Enter opens one, Esc clears. `/` focuses search from anywhere.
- Tabs: WAI-ARIA tabs pattern (roving `tabIndex`, ←/→, `aria-controls`, `role="tabpanel"`). `1`-`4` jump to tabs.
- Sliders: PageUp/PageDown = 10× step, and `r` on a focused field resets it.
- Heatmap: arrow-key cell focus with Enter to apply. Currently it is mouse-only and has `role="img"`.

### 3.5 Smaller behaviour wins (P3)
- `document.title = "AAPL $187 · +12% · Mosa"`.
- Recent tickers: store `{ticker, name, lastValue, ts}`, show the name, × to remove, "Clear". Include unsupported tickers, marked as such.
- Relative tab: persist `w` (§B13). Show "first load ~10 s" progress with elapsed seconds.
- Heatmap pick: show a confirmation toast with Undo (ties to §3.2).

---

## 4. Phases and sequencing

| Phase | Items | Effort | Notes |
|---|---|---|---|
| **1. State integrity and errors** | B1, B3, B4, B5, B6, B7, B10, B11, B12 | M (about 1 week) | All small and independent. Lands with tests from §2 |
| **2. Shareable state and safety net** | §3.1 URL state (+ SPA fallback fix), §3.2 undo, B2, §3.3 dirty summary, B13 | M (1-2 weeks) | URL state needs `normalise()` from B1 and the per-ticker draft from B3 |
| **3. Contract** | B16 codegen + CI drift, B17, B18 | M | Needs `app/data` restored to run the API tests |
| **4. Product coherence and polish** | B14 POST relative with assumptions, B8, B9, B15, §3.4 keyboard, §3.5 | M | B14 is a small API change, but needs a UX decision on what bear/bull mean for a custom DCF |

Priority overview: **P1** B1-B7, B14, §3.1. **P2** B8-B13, B15, B16, §3.2-3.4. **P3** B17, B18, polish.
