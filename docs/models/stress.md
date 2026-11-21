# Macro stress scenarios (#108)

"What if this goes like 2008?" Each template replays a real episode on the current assumptions. It applies the episode's market shocks, plus the company's own operating hit from its filings for that episode. The result is an `AssumptionPatch` (#98), so a stressed valuation runs through the same `value()` and `montecarlo.run()` as any other edit; there is no separate stress model. Code: `app/engine/stress.py`. API: `POST /api/companies/{t}/stress`. CLI: `mosa stress T`. MCP tool: `stress`.

## Templates

| Template | Market shocks (applied as permanent repricing) | Company shock |
|---|---|---|
| `gfc_2008` | ERP +2.06 pt (Damodaran implied, 4.37% at end-2007 to 6.43% at end-2008); Baa spread +3.30 pt added to the pre-tax cost of debt (FRED BAA10Y 2.52% on 2007-12-31 to 5.82% on 2008-12-31) | Own FY2008 to FY2009 revenue change as year-1 growth; own FY2010 and FY2011 growth as years 2 and 3; starting EBIT margin moved by the fall from FY2007 to the lowest of FY2008/FY2009 |
| `rates_2022` | 10-year Treasury +2.36 pt (FRED DGS10 1.52% to 3.88%); ERP +1.70 pt (4.24% to 5.94%); Baa spread +0.14 pt (1.85% to 1.99%) | none |
| `covid_2020` | Baa spread +1.95 pt (1.98% on 2019-12-31 to 3.93% on 2020-03-31) | Own FY2019 to FY2020 revenue change as year-1 growth; own FY2021 growth as year 2; starting margin moved by FY2019 to FY2020 |

## Rules
- **Shocks only make things worse.**
  - A company that grew through the episode (AAPL in 2009) gets no revenue shock.
  - A rising margin gets no margin shock.
  - A shock milder than the current year-1 growth is not applied.
- **Recovery is replayed but capped.** The company's own growth in the years after the shock is applied, but stressed revenue never rises above the unstressed forecast. This drops acquisitions and catch-up beyond the base path: KO's FY2011 +32.5% came from buying its North American bottler.
- **Falls in the 10-year yield in 2008 and 2020 are not applied.** They were flight-to-safety moves while corporate borrowing costs rose, and a lower discount rate would make a stress raise value.
- **Margins recover; market shocks stay.** The margin shock moves the starting margin, so it recovers toward the target over `margin_converge_years`. The market shocks stay for the whole valuation: it is a "valued at the bottom" view, not a forecast.
- **Explicit WACC overrides.** If `wacc_override` is set, it moves by the equivalent change: (1 − D/V)(Δrf + β ΔERP) + D/V (Δrf + Δspread)(1 − t).
- **Generic fallback, flagged as approximate.** With no filings for the episode, the shock is −10% revenue and −3 pt margin for 2008 (about the S&P 500 aggregate in 2009), or −5% and −2 pt for 2020. Fundamentals keep `long_history` (revenue and EBIT for every fiscal year since XBRL began, 2009 10-Ks include FY2007-FY2008 comparatives), so most large caps use their own history.
- **Monte Carlo per scenario.** Each scenario runs 4,000 draws centred on the stressed assumptions, with the same seed as the unstressed run.

## Checked live (2026-11-21)
| Ticker | Episode | Own shock (matches filings) | Value change |
|---|---|---|---|
| CAT | 2008 | revenue −36.9% (51.3B to 32.4B), margin −9.2 pt, then +31.5% / +41.2% | −55% |
| CAT | 2020 | revenue −22.4%, margin −4.5 pt, then +22.1% | −35% |
| KO | 2008 | revenue −3.0%, margin up (no margin shock), recovery capped | −32% |
| AAPL | 2008 | revenue +14.4% (no operating shock; market shocks only) | −29% |

`rates_2022` moves values 35-50% for long-duration names because rf and ERP both rise permanently with terminal growth unchanged. Breakeven inflation fell in 2022 (FRED T10YIE 2.56% to 2.30%), so no offsetting rise in nominal growth is justified. Read it as the textbook DCF sensitivity to a 4-point higher discount rate, not as what prices did in 2022.
