# Residual Income (financials) – TODO, phase 5

## Why
For banks/insurers/lenders (and fintechs like SOFI) debt and deposits are operating inputs, so FCFF, WACC and net-debt subtraction are meaningless. Value equity directly. The gap is the model and the bank-specific data, not data availability.

## Model
Equity value = BV_0 + Σ PV[(ROE_t − Ke) × BV_{t−1}] + PV(terminal residual income).
- Ke = rf + β·ERP.
- Drivers: ROE path (fade to sustainable ROE), book-value growth, payout ratio, terminal growth.
- Use tangible book where intangibles are large.
- Cross-checks: P/TBV vs ROTCE, DDM for mature dividend payers.

## Extra data (EDGAR tags, banks use different taxonomy)
Loans, deposits, net interest income, net interest margin, provision for credit losses, tangible common equity, CET1 ratio. Tag mapping needs a financials block.

## Engine integration
Implements the same interface as `dcf.py`. Sector routing on SIC/industry. Monte Carlo variables: ROE, BV growth, Ke, terminal growth.

## Open questions
- Insurers (float, reserves) may need their own variant; keep out of v1 of this model.
- Fintechs with unstable ROE (SOFI): scenario-driven ROE path is the main input.
