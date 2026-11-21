# Quality scores (#105)

A margin of safety on a distressed or manipulated balance sheet is illusory. The Quality tab, `GET /api/companies/{t}/quality` and `app/engine/quality.py` compute three published screens on the latest fiscal year against the one before, using the same normalised SEC annual periods the valuation uses. Every component comes with its formula, value, weight and contribution. Banks and insurers are excluded: the models were fitted on industrial companies.

## Altman Z and Z''
**Which model** depends on the SIC code. SIC 2000-3999 (manufacturing, the population Altman fitted on) uses Z; every other company uses Z''. Z'' drops the sales term, because asset turnover varies too much across industries, and uses book equity.

| Model | Formula | Zones |
|---|---|---|
| Z | 1.2 WC/TA + 1.4 RE/TA + 3.3 EBIT/TA + 0.6 MVE/TL + 1.0 Sales/TA | > 2.99 safe, 1.81-2.99 grey, < 1.81 distress |
| Z'' | 6.56 WC/TA + 3.26 RE/TA + 6.72 EBIT/TA + 1.05 BVE/TL | > 2.60 safe, 1.10-2.60 grey, < 1.10 distress |

- **Terms:** WC is working capital (current assets minus current liabilities). RE is retained earnings (`RetainedEarningsAccumulatedDeficit`). MVE is market cap (price × cover-page shares). TL is total liabilities.
- **Missing inputs:** if any input is missing there is no score, never a partial sum.
- **Sources:** Altman (1968), *J. Finance* 23(4); Altman (2000), "Predicting financial distress of companies" (Z'').

## Beneish M (8 variables)
M = −4.84 + 0.920 DSRI + 0.528 GMI + 0.404 AQI + 0.892 SGI + 0.115 DEPI − 0.172 SGAI + 4.679 TATA − 0.327 LVGI. Above −1.78, the profile looks like the manipulators in Beneish's sample.

The indices compare year t with year t−1:
- **DSRI:** receivables/sales.
- **GMI:** prior gross margin / current gross margin.
- **AQI:** 1 − (current assets + net PP&E + securities)/TA.
- **SGI:** sales growth.
- **DEPI:** prior D&A/(D&A + net PP&E) over the current value. D&A stands in for depreciation.
- **SGAI:** SG&A/sales.
- **LVGI:** (current liabilities + long-term debt)/TA.
- **TATA:** (net income − CFO)/TA.

**Missing inputs.** A missing index is set to its neutral value (1, or 0 for TATA), which is the usual practice in the literature, and the index is marked "set to neutral" with the inputs it lacked. A company with every index at 1 and no accruals scores −2.48.

Source: Beneish (1999), "The Detection of Earnings Manipulation", *Financial Analysts Journal* 55(5).

## Piotroski F
There are nine binary signals:
- **Profitability (4):** ROA > 0, CFO > 0, ROA improving, CFO/assets > ROA.
- **Funding (3):** long-term debt/assets falling, current ratio rising, no new shares (diluted shares not up).
- **Efficiency (2):** gross margin rising, asset turnover rising.

ROA and turnover use beginning-of-year total assets. 8-9 is strong and 0-2 weak.

**Missing inputs.** A signal that cannot be computed is left out and shown as missing, so the score reads e.g. "6 of 8". The zone is rescaled to the 9-signal scale.

Source: Piotroski (2000), *J. Accounting Research* 38.

## Accrual checks
| Check | Formula | Warning sign |
|---|---|---|
| Sloan accruals | (net income − CFO) / average total assets | above about 10% |
| Cash conversion | CFO / net income | persistently below 1 |
| SBC share | SBC / free cash flow | high values mean much of FCF is paid in stock |

## Checked live (2026-11-21)
| Ticker | Model | Score | Beneish M | Piotroski F |
|---|---|---|---|---|
| AAPL (SIC 3571) | Z | 12.75 safe | −2.49 | 9 of 9 |
| KO (2080) | Z | 5.63 safe | −2.35 | 7 of 9 |
| CAT (3531) | Z | 4.09 safe | −2.40 | 6 of 9 |
| AMC (7830) | Z'' | −4.72 distress | −2.84 (GMI, SGAI set to neutral) | 2 of 8 weak |
| PTON (3949) | Z | −1.16 distress | −3.40 | 7 of 9 |

The golden unit tests (`tests/engine/test_quality.py`) are hand-computed from the formulas above. One of them checks the neutral-profile anchor of −2.48.
