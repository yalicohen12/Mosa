# Relative Valuation

## Multiples
P/E, P/B, P/S, EV/Sales, EV/EBITDA, EV/EBIT, EV/FCFF (TTM and forward where the user supplies forecasts).

EV/FCFF (`ev_fcf` in the API) uses unlevered free cash flow, so numerator and denominator are both whole-firm claims: FCFF = (CFO - capex) + interest expense x (1 - t), with t the effective tax rate clamped to [0, 35%] (21% when pretax income is not positive). The current, peer and own-history multiples share this definition (`PeriodData.fcff`).

## Comparisons
1. **Own history:** multiple at each filing date, point-in-time (price on date ÷ fundamentals known at that date). Show median/percentile bands.
2. **Peers:** curated peer list per ticker (default from sector/industry, user-editable). Show median and range.
3. **Industry (Damodaran):** reference only.

## Implied value
Implied price = peer/historical median multiple × company metric (adjusted to equity for EV multiples). Each yields a bar in the football field.

## Caveats surfaced in UI
Negative earnings -> multiple not meaningful (shown as n/m). Cyclical companies: use normalised/mid-cycle earnings option.

## Blend
Intrinsic value shown = weighted DCF and relative (default 50/50, user adjustable), with each component always visible.

The DCF side follows the user's live assumptions: `POST /api/companies/{t}/relative` with `{assumptions, dcf_weight}` values them once (mid) and keeps the default bear/bull spread in proportion to the default base (low = mid x bear/base, high = mid x bull/base; in dollars when the default base is not positive). With the default assumptions this equals the default scenario values. `GET` stays as the defaults-only view; `dcf_source` says which one was used. Peers and history are cached per ticker, so only one valuation runs per request.

## Financials (residual-income companies)
`GET /api/companies/{t}/relative` for `model == "ri"` uses **P/E, P/B, P/TBV only** (no EV or sales multiples).
- **Metrics** (per share, on the cover-page share count of `RIBase`): EPS = net income to common / shares (TTM, else last FY), total book, tangible book. Multiple = price / metric; non-positive metric -> n/m.
- **Own history:** annual only (`FinPeriod` has no filing date): price on the first bar >= FY end + 60 days, divided by that FY's per-share figures (shares split-adjusted). Stats need >= 5 points (quarterly fcff history needs 8).
- **Peers:** only `sector_model == "residual_income"` companies; fcff names are skipped with a reason. Candidates still come from yfinance Industry/Sector, so many are skipped (skip list kept).
- **Implied value:** peer / history p25, median, p75 multiple x the per-share metric. Blend basis is P/E and P/TBV (P/B is shown but excluded, as it ignores intangibles).
- **Football field:** "Residual income (bear-bull)" bar (kind `dcf`, so the web renders it unchanged), P/E, P/B, P/TBV peer and own-history bars, 52-week range, blended. The `dcf` / `dcf_weight` fields carry the residual-income value and its weight.
