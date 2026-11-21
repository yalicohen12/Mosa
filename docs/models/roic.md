# ROIC tree and sustainable growth (#118)

Code: `app/engine/roic.py`, endpoint `GET /api/companies/{t}/roic`, card on the Overview tab.

Growth costs reinvestment. A business that reinvests a share RR of its after-tax operating profit at a return ROIC can grow operating profit at about

    g = RR × ROIC

without outside capital (the fundamental growth equation; Damodaran, *Investment Valuation*, ch. 11; Koller et al., *Valuation*, ch. 3). A DCF whose growth sits well above that assumes capital it does not show, or returns it has never earned.

| Quantity | Definition |
|---|---|
| NOPAT | EBIT × (1 − effective tax rate), tax = income tax ÷ pretax income clamped to [0, 35%]; 21% when unusable |
| Invested capital (operating) | total assets − cash and investments − equity-method stakes − (current liabilities − current debt) − operating-lease liability |
| Invested capital (fallback) | equity + debt + minorities − cash and investments, when current liabilities are not reported |
| ROIC | NOPAT ÷ average invested capital (start and end of year) = NOPAT margin × capital turnover |
| Reinvestment | change in invested capital over the year |
| Reinvestment rate (3 years) | sum of reinvestment ÷ sum of NOPAT over the last 3 fiscal years |
| Return on new capital (ROIIC) | change in NOPAT ÷ sum of reinvestment, over up to 5 years |
| Sustainable growth | 3-year reinvestment rate × latest ROIC |

Choices:
- The lease liability and equity-method stakes are left out of invested capital because EBIT is already after lease cost and excludes the stakes' income; keeping numerator and denominator consistent matters more than matching any one vendor's ROIC.
- No figure is shown when invested capital is not positive (cash exceeds operating capital), when ROIC is not positive, or when 3-year NOPAT is not positive; each case gets a note instead of a misleading number.
- The card compares the first-five-year revenue CAGR of the inputs on screen with sustainable growth and warns when it is more than 3 points higher. Revenue and operating profit grow together when margins are stable; with expanding margins the gap overstates the problem, which the warning text does not hide.
