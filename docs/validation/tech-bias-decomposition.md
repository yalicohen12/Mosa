# Technology bias: decomposition and fix (2026-11-20)

Per-ticker data: `tech-bias-decomposition.csv` (159 positive-base FCFF names, **baseline rules**). Columns: base/price `ratio`; the assumptions (`g1`, margin start `m0` / target `m1`, `conv`, `wacc`, `beta`, `tax`, `capex_da` = terminal capex minus D&A, `nwc`, `sbc`, `tv` share); the single assumption that would make value = price (reverse DCF: `imp_g` = year-1 growth, `imp_m` = target margin, `imp_w` = WACC; empty = no solution in range); and one-at-a-time counterfactual base/price (`cf_*`: SBC added back, WACC -1pt, growth y1 +5pt, target margin +5pt, a 15-year growth fade truncated to 10 years, margin converging over 10 years).

## Sector medians (baseline)

| sector | n | base/price | g1 | margin start | margin target | WACC | beta | implied g1 | implied margin | implied WACC | TV share |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Technology | 22 | 0.49 | 15.5% | 26.8% | 26.6% | 10.8% | 1.39 | 23.6% | 36.7% | 6.4% | 0.52 |
| Communication | 14 | 0.96 | 15.1% | 19.3% | 18.8% | 9.5% | 1.18 | 15.1% | 17.2% | 8.3% | 0.63 |
| Consumer Cyclical | 29 | 0.95 | 8.1% | 10.0% | 10.0% | 9.1% | 1.09 | 9.6% | 10.3% | 8.5% | 0.54 |
| Healthcare | 19 | 0.83 | 7.3% | 15.6% | 16.0% | 7.3% | 0.67 | 9.5% | 17.7% | 6.9% | 0.62 |
| Industrials | 21 | 0.82 | 6.9% | 13.4% | 11.1% | 8.3% | 0.93 | 14.5% | 15.5% | 6.7% | 0.57 |
| Consumer Defensive | 13 | 0.76 | 3.0% | 14.5% | 12.2% | 7.0% | 0.57 | 8.4% | 16.0% | 6.0% | 0.64 |
| Basic Materials | 16 | 0.75 | 5.2% | 11.7% | 10.2% | 8.2% | 0.93 | 16.7% | 12.9% | 7.1% | 0.60 |
| Utilities | 8 | 1.03 | 7.1% | 24.5% | 22.5% | 6.3% | 0.60 | 7.6% | 20.9% | 6.2% | 0.75 |
| Energy | 14 | 1.54 | 4.0% | 19.1% | 20.1% | 7.3% | 0.68 | -3.7% | 12.9% | 9.7% | 0.63 |
| all | 159 | 0.86 | 7.3% | 15.6% | 15.0% | 8.3% | 0.93 | 10.9% | 15.5% | 7.5% | 0.60 |

One-at-a-time counterfactual medians (base/price), Technology vs all: baseline 0.49 / 0.86; SBC added back 0.64 / 1.00; WACC -1pt 0.56 / 1.12; growth y1 +5pt 0.59 / 1.13; margin target +5pt 0.56 / 1.28; 15-year fade 0.53 / 0.91; 10-year margin convergence 0.49 / 0.87.

## Ranked drivers of the tech gap

1. **Discount rate (largest).** Tech median WACC is 10.8% (beta 1.39, rf 5.07%, ERP 4.23%) and the market-implied WACC on our cash flows is 6.4%, a 4.4 pt gap; for every other sector the gap is 1-2 pts (energy is the other sign). The beta is not a measurement artefact: regression beta 1.44 vs Damodaran industry relevered beta 1.32 for tech. So CAPM inputs are internally consistent, and the market implicitly prices tech at a much lower rate and/or much longer growth.
2. **Growth duration.** Our growth fades linearly from g1 to 2.5% over 10 years (average growth about (g1+2.5%)/2), so durable compounders (MSFT g1 16%, implied y1 growth 33%) lose their excess-return years. A longer fade lifts tech but also everything else (20-year fade, all names: 0.83 -> 1.02; tech only 0.46 -> 0.57), and does nothing for low-growth names (TXN 0.21).
3. **SBC (moderate, not a bug).** SBC is expensed (EBIT is GAAP, nothing added back), which is right when the share count is not diluted forward; no double counting found. Adding it back moves tech 0.49 -> 0.64 but is an accounting-policy choice, not a rule fault, and overstates value for CRWD/PANW/DDOG-type names.
4. **Margin target** is within 1 pt of today's margin in tech (26.6% vs 26.8%); +5pt gives 0.56. No operating-leverage evidence in the rule either way; left alone.
5. Not drivers: tax (tech 10-20%), terminal growth, capex vs D&A (terminal capex >= D&A already), NWC (negative NWC is a cash source in AAPL/MSFT/ORCL, flatters value), TV share (0.52, lowest of the big sectors).
6. Single-name issues, not rules: TXN (capex 19% above D&A), AMD (g1 at the 30% cap but 10% tax/NWC 24%), ORCL (capex 32% above D&A: AI build-out), CRWD/PANW (SBC 22% of revenue, loss-making target).

## Rules shipped (both general, both PLACEHOLDER)

1. **Terminal beta reversion**: beta above 1.0 reverts to 1.0 in the terminal stage only (stable growth looks like the market). Terminal WACC = WACC - (beta-1) x ERP x (1-D/V). Low betas stay (business-model property). Constant `TERMINAL_BETA`; engine field `terminal_wacc_delta`.
2. **ROIC-gated growth hold**: if not cyclical and ROIC (TTM EBIT x (1-t) over last-FY equity+debt+leases+NCI-cash) > 1.5 x WACC and g1 > 5%, growth stays at g1 for 3 extra years before the linear fade. Constants `GROWTH_HOLD_ROIC_MULT`, `GROWTH_HOLD_YEARS`; engine field `growth_hold_years`.

## Before / after (whole universe, `scripts/universe_report.py`, base/price, positive bases)

| sector | n | before median | before IQR | after median | after IQR |
|---|---|---|---|---|---|
| Technology | 22 | 0.49 | 0.20 - 0.75 | 0.55 | 0.22 - 0.93 |
| Financial Services | 28 | 0.69 | 0.55 - 0.89 | 0.73 | 0.55 - 0.89 |
| Basic Materials | 16 | 0.75 | 0.34 - 1.62 | 0.80 | 0.35 - 1.70 |
| Consumer Defensive | 13 | 0.76 | 0.45 - 1.10 | 0.76 | 0.45 - 1.18 |
| Industrials | 21 | 0.82 | 0.47 - 0.96 | 0.90 | 0.55 - 1.28 |
| Healthcare | 19 | 0.83 | 0.63 - 1.28 | 0.93 | 0.64 - 1.37 |
| Consumer Cyclical | 29 | 0.95 | 0.74 - 1.93 | 0.97 | 0.77 - 1.97 |
| Communication Services | 14 | 0.96 | 0.42 - 1.98 | 1.23 | 0.54 - 2.05 |
| Utilities | 8 | 1.03 | 0.60 - 1.46 | 1.03 | 0.60 - 1.46 |
| Energy | 14 | 1.54 | 1.31 - 1.88 | 1.54 | 1.31 - 1.88 |
| overall | 184 | 0.84 | 0.46 - 1.44 | 0.90 | 0.52 - 1.50 |

Failure modes: crashes 21 -> 21; negative base 12 -> 12 (same names); ordering violations 8 -> 8; |log| > ln 3 outliers 39 -> 38 (low side 32 -> 28; new high-side M, CLF, LULU, V 3.5x -> 4.1x); TV share > 90%: 7 -> 8 (DDOG 0.92 joins; RBLX 1.54 -> 1.38, TSLA 1.37 -> 1.24). Full runs: `universe-2026-11-20.*` (before), `universe-after-tech-bias.*` (after).

Verdict: the tech median improves 0.49 -> 0.55 but stays below 0.6. No general rule found that closes the rest without a lower discount rate or a longer horizon applied to every sector; see residual concerns in the report.
