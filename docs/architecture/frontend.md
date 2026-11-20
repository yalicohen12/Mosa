# Frontend

Stack: **Vite + React + TypeScript + Apache ECharts** (via `echarts-for-react` or direct). Rationale in [decisions](decisions.md).

## Pages / views
1. **Search / home**: ticker search, recent tickers.
2. **Company valuation** (main): header (price, intrinsic value, margin of safety), tabs:
   - *Overview*: price vs intrinsic value, football field (DCF, multiples, 52w range).
   - *DCF*: assumption panel (sliders + numeric inputs, scenario presets), forecast table, terminal-value share, sensitivity heatmap, reverse DCF.
   - *Relative*: multiples vs own history and peers.
   - *Monte Carlo*: distribution editor, histogram with price marker, percentile table, P(value>price), tornado.
   - *Financials*: historical statements and ratios, data-quality flags.

## State and data flow
- Assumptions live in one client-side store (React state/zustand). On change, debounced (~150 ms) POST to `/valuation`; stale responses are dropped. Monte Carlo is run on demand (button) or debounced with a larger delay.
- Server state via TanStack Query.

## Charts needed
Line (price/value), football field (floating bars), heatmap (sensitivity), histogram (MC), tornado (horizontal bars), fan chart for forecast bands.

## Conventions
Dark/light via CSS variables, mobile-friendly layout, no component library at first (plain CSS modules); add one only if forms get painful.

## Implementation notes (2026-11-20)
Built in `web/src`: `store.ts` (zustand), `hooks.ts` (debounce + queries), `bounds.ts` (slider limits from API), `theme.ts` (chart colours from CSS variables), `components/` (AssumptionPanel, SliderField, Results, both charts), `pages/Pages.tsx`. Fixtures in `src/fixtures/` run with `VITE_USE_FIXTURES=1`. Checks: `npx tsc --noEmit`, `npx vitest run` (6 tests), `npm run build`. Run the app with `./dev.sh` (API :8000, Vite :5173 with `/api` proxy); production: `npm --prefix web run build` then uvicorn serves `web/dist`.

### Relative tab (2026-11-20)
`components/Relative.tsx` (blend card with 300 ms-debounced DCF-weight slider, football field, multiples table, 5 history small multiples, peers panel + editor), pure helpers in `relative.ts` (`fieldRows` adds greyed n/m rows for multiples the API omitted from `football_field.bars`; tested), `useRelative` in `hooks.ts`, `getRelative`/`putPeers` in `api/client.ts` (fixture `fixtures/relative.json`). Peer edits are drafted locally and sent with Apply (each PUT recomputes peers, ~10 s, spinner shown). D&A badges come from company `data_quality` (field `da` / `ttm_*_from_fy`) since `/relative` does not return them, and appear on EV/EBITDA for the company only; peer rows carry no flags.

### Residual income (2026-11-20)
Financials: `/company` returns `model:"ri"` (default `"fcff"`); `pages/Pages.tsx` dispatches to `RICompany`. Assumptions in `useRI` (store.ts, persisted per ticker in localStorage), panel/results in `components/RI.tsx`, slider limits `RI_LIMITS` in `bounds.ts`, pure helpers `ri.ts`. Sensitivity and Monte Carlo send `model:"ri"` (Ke x roe_end grid; MC vars roe_start, roe_end, payout, cost_of_equity, terminal_growth). Relative tab for financials shows P/E, P/B, P/TBV (`multsFor` in `relative.ts`). Fixtures: `company-ri.json` (JPM), `company-ri-sofi.json` (SOFI), `valuation-ri.json`, `sensitivity-ri.json`, `mc-*-ri.json`, `relative-ri.json`.
