# Phase 3 – Relative valuation (backend)

## Data flow
`GET /api/companies/{t}/relative` -> `routes._get(t)` (DCF scenario values, unsupported-sector status) -> `service.get_fundamentals` + `prices.get_prices` -> `inputs.base_from_fundamentals` / `ttm_metrics` -> `relative.current_multiples`.
Peers: `PeerService.resolve(t)` -> candidates (user override from the `peer_overrides` table in mosa.db, else yfinance `Industry.top_companies` then `Sector.top_companies` as padding; cached 30 days in `DATA_DIR/peer_candidates.json`) -> each scored in parallel with our pipeline (`peers.company_row`, 1h in-process cache). Default set: first 8 usable candidates with market cap >= $2B; custom set: all usable (no cap filter). Skipped peers (financial/REIT, no EDGAR facts i.e. foreign filer, no revenue, small cap, beyond limit) are returned with a reason.
History: `multiples.historical_multiples` (quarterly, ~10y). Result cached per ticker for 1h; the blend is recomputed per request so `dcf_weight` is free. PUT peers clears the cache.

## Definitions
- Multiples (TTM): P/E, P/B, P/S (market cap = price x diluted shares, ADR 007), EV/Sales, EV/EBITDA, EV/EBIT, EV/FCF (`ev_fcf`; history field `ev_fcff`). Non-positive denominator -> null (n.m.).
- EV = mcap + debt + NCI + preferred - cash&investments; operating leases excluded (ADR 011).
- Stats (peers: needs >=3 values; history: >=8): median, p25, p75, min, max, n. History adds `current` and `percentile` (share of history <= current).
- Implied price: equity multiples -> multiple x metric / shares; EV multiples -> (multiple x metric - debt - NCI - preferred + cash) / shares. Non-positive metric or equity -> null. Range: low=p25, mid=median, high=p75 for peers and own history.
- Relative value = median over the *available* core multiples (P/E, EV/EBITDA, EV/EBIT, EV/FCF) of the peer-implied low/mid/high. P/B, P/S, EV/Sales are shown but excluded from the blend (they ignore margins). None if no core multiple is usable.
- Blend = w*DCF + (1-w)*relative on low/mid/high; DCF = bear/base/bull. If one side is missing the other gets weight 1 (`dcf_weight` in the response is the weight actually used).
- Football field bars `{label, low, mid, high, kind}`: kind `dcf` | `peer` | `history` | `range52w` (low/high of daily lows/highs, last year; mid = last price) | `blend`; plus `price` marker.

## Endpoints
- `GET /api/companies/{t}/relative?dcf_weight=0.5` -> `{status, ticker, price, as_of, metrics, multiples, peers:{source, rows, skipped, stats}, history:{series, stats}, implied:{peers, history}, relative_value, dcf, football_field, blended, warnings}`. Unsupported sectors: `{status:"unsupported", reason, ...}` (200).
- `GET /api/companies/{t}/peers` -> `{source, tickers, skipped, override}`.
- `PUT /api/companies/{t}/peers` body `{tickers: [...]|null}` (null/[] resets to default; uppercased, deduped, self removed, max 15).

## Deviations / simplifications
- Router is `app/api/relative.py` (routes.py untouched); `ttm_metrics` added to `engine/inputs.py`.
- Leases excluded from relative EV (ADR 011).
- Sector top-companies pad the peer list when the industry is tiny (AAPL: consumer electronics has only Sonos etc.), so default peers can be loose (KO gets WMT; AAPL gets MU/AMD/PLTR). Users should edit them.
- Normalised/mid-cycle earnings option from the model doc not built. Forward multiples not built. Damodaran industry reference not included.
- No "refresh" for peer rows; 1h in-process cache.

## Open questions
- Better default peers (SIC code match from EDGAR submissions, or size/growth similarity)?
- Should sales multiples ever enter the blend (e.g. for loss-makers where all profit multiples are n.m.)?
- Gaps in D&A (AMD, CSCO show EV/EBITDA n.m. while EV/EBIT works) are a data-layer issue to investigate.

## Follow-ups after review (lead, 2026-11-20)
- **Default peers are now size-ranked:** all yfinance industry/sector candidates are scored, then the 8 closest in log market cap to the target are kept (AAPL -> MSFT, NVDA, AVGO, AMD, MU, PLTR, CSCO, ORCL; KO -> PG, COST, PM, PEP, WMT, MO, MNST, MDLZ). First load is still a few seconds. Custom overrides are untouched.
- **TTM fallback to latest FY for annual-only fields:** CSCO reports D&A only in its 10-K, so quarterly/TTM D&A was empty and EV/EBITDA came out n.m. The data layer now uses the latest FY value for TTM `da`, `sbc` and `interest_expense` (flag `ttm_<field>_from_fy`). AMD's D&A is additionally `da_partial` (only the `Depreciation` tag exists, ~$0.5B vs several $B real), so its EV/EBITDA is overstated; treat it with the flag in mind.
