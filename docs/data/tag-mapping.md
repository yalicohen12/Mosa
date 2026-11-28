# XBRL Tag Mapping

`normalize.py` maps canonical fields to ordered us-gaap tags. **Selection is per period, not per company**: for each (field, period) take the first tag in the list that has a value for that period, so history stitches across tag changes (NVDA, AAPL, AMZN all switched tags over time). The tag used is recorded per field in `Fundamentals.quality.tags_used`.

Verified 2026-11-20 against live `companyfacts` for AAPL MSFT NVDA AMZN KO XOM JNJ WMT HD CAT NFLX UBER TSLA JPM SOFI (latest FY = FY2025/FY2026 10-K).

## Mapping (verified fallback order)
| Field | Tags in order | Verified notes |
|---|---|---|
| revenue | `RevenueFromContractWithCustomerExcludingAssessedTax`, `Revenues`, `SalesRevenueNet`, `RevenueFromContractWithCustomerIncludingAssessedTax` | AAPL/MSFT/AMZN/JNJ/HD/SOFI use the first; NVDA/KO/XOM/CAT/NFLX/UBER use `Revenues`; WMT/TSLA have both (same value). AAPL/MSFT `Revenues` and `SalesRevenueNet` are stale (<=2018). |
| cogs | `CostOfGoodsAndServicesSold`, `CostOfRevenue`, `CostOfGoodsSold` | `CostOfRevenue`: NVDA, WMT, HD, NFLX, TSLA, SOFI. Uber: `CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization` (add as 4th). **Missing:** XOM (no COGS), JPM. Gross profit: only AAPL/MSFT/NVDA/KO/JNJ/HD/CAT/TSLA report `GrossProfit`; always compute revenue − cogs, don't read it. |
| ebit | `OperatingIncomeLoss`; fallback `pretax + interest_expense` | **Missing `OperatingIncomeLoss`:** XOM, JNJ (fallback works: XOM 41.27B+0.60B; JNJ 32.58B+0.97B incl. other income, flag `ebit_derived`), JPM, SOFI (financials: n/a). |

**Derived EBIT (no `OperatingIncomeLoss`).** `ebit = pretax + interest_expense - sum(non-operating items present for that period)`, so equity-method income, asset/business/investment gains and interest/investment income do not inflate the operating margin (COP FY2025: 26.7% -> 22.1%). Items, each subtracted only if its tag exists (first tag found per item; missing tag = no adjustment, as before): `IncomeLossFromEquityMethodInvestments`; `GainLossOnSaleOfPropertyPlantEquipment` / `GainLossOnDispositionOfAssets`; `GainLossOnSaleOfBusiness`; `GainLossOnSaleOfInvestments` / `...EquityInvestments` / `GainLossOnInvestments`; `InvestmentIncomeInterest` / `InvestmentIncomeInterestAndDividend`. Sign: values are taken as reported (income/gain positive, loss negative) and subtracted, so losses are added back (a one-off loss is not operating either); equity-method losses are added back for the same reason, since equity income is excluded from EBIT by convention (the stake is valued as a non-operating asset, not in the FCFF). Not removed: `NonoperatingIncomeExpense` / `OtherNonoperatingIncomeExpense` (net catch-alls that may include interest expense or operating items). Reported `OperatingIncomeLoss` is never adjusted. Flag `ebit_derived` message lists the removed items (`removed equity_income=...`). Quarters/TTM use the same rule per period (cash-flow gains are YTD and difference like the other flows).

| d&a (cash-flow) | `DepreciationDepletionAndAmortization`, `DepreciationAmortizationAndAccretionNet`, `DepreciationAndAmortization`; else components: max(`OtherDepreciationAndAmortization`, `Depreciation`) + `AmortizationOfIntangibleAssets` | WMT only has `DepreciationAmortizationAndAccretionNet` (also JPM). **MSFT, AVGO, ORCL, AMD have no combined tag** and report depreciation and intangible amortization as separate lines, so D&A = their sum (flag `da_components`). `OtherDepreciationAndAmortization` already contains depreciation (AMD), so the larger of it and `Depreciation` is used, never both. Finance-lease ROU amortization is left out (capex excludes finance-lease additions). Depreciation with no intangibles tag -> flag `da_partial`. |
| sbc | `ShareBasedCompensation`, `AllocatedShareBasedCompensationExpense` | WMT, CAT only have `Allocated...`. **Missing:** XOM -> null + flag `sbc_missing`. |
| interest expense | `InterestExpenseNonoperating`, `InterestExpense`, `InterestExpenseDebt`, `InterestAndDebtExpense` | AAPL stopped tagging after FY2023; CAT none current. Missing -> null (Kd then defaults from rating/Damodaran). |
| pretax income | `IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest`, `...BeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments` | AMZN uses the second. |
| tax | `IncomeTaxExpenseBenefit` | All present. |
| net income | `NetIncomeLoss` (attributable to parent) | Present everywhere. `ProfitLoss` = incl. NCI; CAT/XOM/WMT/KO/UBER/TSLA also report it. |
| diluted shares | `WeightedAverageNumberOfDilutedSharesOutstanding`, `WeightedAverageNumberOfSharesOutstandingBasic` | **XOM missing diluted** -> basic fallback + flag. NVDA history was restated for the 10:1 split (2.507B -> 25.07B in later filings): latest-`filed` dedupe handles years that later filings restated. Years only ever filed before a split (AAPL FY2017, NVDA before FY2022) are restated too: splits are inferred from comparatives that a later filing restated by a split ratio (1.5x-50x; larger jumps are unit slips), and every count filed before that filing is multiplied by the ratio and moved to the new basis (`shares_filed`), flag `split_adjusted`. |
| shares outstanding (current) | `dei:EntityCommonStockSharesOutstanding` (latest by `end`) | One value per filing for all 15 (no multi-class here; GOOGL/BRK-style filers report several rows per date -> sum, flag). Cover-page date, newer than balance sheet. |
| cfo | `NetCashProvidedByUsedInOperatingActivities`, `...ContinuingOperations` | All present. |
| capex | `PaymentsToAcquirePropertyPlantAndEquipment`, `PaymentsToAcquireProductiveAssets` | **Productive assets:** NVDA, AMZN, HD, SOFI (AMZN/NVDA PP&E tag stale). JPM none (financial). |
| cash | `CashAndCashEquivalentsAtCarryingValue` (TSLA only this); restricted-cash variant only as last resort | JPM: `CashAndDueFromBanks` (financial). |
| short-term investments | `MarketableSecuritiesCurrent`, `ShortTermInvestments`, `OtherShortTermInvestments` | AAPL/NVDA/AMZN/JNJ/UBER: Marketable; MSFT/NFLX/TSLA: ShortTermInvestments; KO: Other; none: XOM, WMT, HD, CAT. Long-term securities (AAPL, MSFT) are NOT counted in v1. |
| other investments (non-traded) | `EquitySecuritiesWithoutReadilyDeterminableFairValueAmount`, plus `AvailableForSaleSecuritiesDebtSecurities` for listed tickers only | Summed. AMZN is the only listed ticker, from period end 2025-09-30; NFLX shows why the debt tag is not general (it equals its cash). |
| debt non-current | `LongTermDebtNoncurrent`, `LongTermDebtAndCapitalLeaseObligations`, `LongTermDebt` (total, minus current), `LongTermNotesPayable`, `DebtLongtermAndShorttermCombinedAmount` (minus current) | KO/XOM/HD only `LongTermDebtAndCapitalLeaseObligations` (already includes finance leases -> don't add them again). NFLX/CAT only `LongTermDebtNoncurrent`. TSLA only `LongTermDebt` (total). |
| debt current | `DebtCurrent` (if present, use ALONE), else sum of `LongTermDebtCurrent`/`LongTermDebtAndCapitalLeaseObligationsCurrent` + `ShortTermBorrowings` + `CommercialPaper` | `DebtCurrent` already contains CP for NVDA/XOM/TSLA (XOM also tags CP separately): summing double counts. AAPL/MSFT/UBER: LTD current + CP. |
| debt missing | (no rule) | **Ford** reports debt only in its own extension tags (`f:`), which SEC company facts omit, so no debt tag matches after FY2020. When a FCFF company pays interest above 0.5% of revenue but has neither a current nor a non-current debt tag, flag `debt_missing` (critical, so reliability is low) rather than silently using 0. A real fix needs the raw 10-K XBRL (#284). |
| finance leases | `FinanceLeaseLiability`, else `...Current` + `...Noncurrent` | Absent: NVDA, KO, JNJ, CAT, NFLX. Null = 0 only if debt tag is not the "...AndCapitalLease" variant. |
| operating leases | `OperatingLeaseLiability`, else `...Current` + `...Noncurrent` | MSFT/JNJ/SOFI total only; AAPL/NVDA etc. all three. Tracked separately; engine decides debt-like treatment. |
| equity | `StockholdersEquity` (parent) | JNJ, CAT only report `StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest` -> subtract `MinorityInterest` (if null, NCI=0 + flag). |
| noncontrolling interest | `MinorityInterest` | Only KO, XOM, WMT, CAT, TSLA (CAT value 0). Others null -> 0. |
| total assets / liabilities | `Assets`, `Liabilities`, `LiabilitiesAndStockholdersEquity` | `Liabilities` missing for AMZN, KO, WMT: use L&E − equity − NCI. |
| current assets / liabilities | `AssetsCurrent`, `LiabilitiesCurrent` | Absent for JPM, SOFI (unclassified balance sheets). |

## Financials (phase 5 only; seen on JPM, SOFI)
No `OperatingIncomeLoss`, no COGS, no capex, no classified balance sheet. Useful tags present: `Deposits`, `InterestIncomeExpenseNet`, `NoninterestIncome`, `NoninterestExpense`, `ProvisionForLoanLeaseAndOtherLosses`, `RevenuesNetOfInterestExpense`, `InterestExpenseDeposits`. SOFI has `LoansReceivableHeldForSale...` and `DebtInstrumentCarryingAmount`, but no `LongTermDebt`.

## Rules
- **Filter `form` to `10-K`, `10-K/A`, `10-Q`, `10-Q/A`.** Facts also carry `8-K`, `DEF 14A` etc.
- **Key periods by (`start`,`end`), never by `fy`/`fp`.** Those describe the *filing* (AAPL FY2025 revenue appears under fy=2025 and fy=2026). Same period, multiple filings: keep latest `filed`. Restatements are real (JNJ revenue FY2021 93.8B vs 78.7B after Kenvue; UBER 2018/2019 restated).
- Duration classes by length: quarter 80-100d, 6M ~180d, 9M ~270d, FY 350-380d (52/53-week years: AAPL ends 27-Sep, JNJ 28-Dec, HD 1-Feb, WMT 31-Jan, NVDA late Jan).
- Cash-flow items arrive only as YTD (Q2 = 6M, Q3 = 9M): quarterly = difference of consecutive YTDs.
- Units: USD (`USD`), shares (`shares`); ignore `USD/shares`, `pure`.
- Ticker resolution gotcha: `company_tickers.json` maps XOM to CIK 2115436 (new holdco "ExxonMobil Holdings Corp", no financials, only registration forms). Real statements are under legacy CIK 34088. Resolver must detect a CIK with no `Assets` facts and flag/follow (see spec open questions).
- Validation: assets = liabilities + equity (+NCI); revenue − cogs vs reported gross profit; flag mismatches > 1%.
- Coverage test set = the 15 tickers above; see [phase-1 spec](../specs/phase-1-data-layer.md).

## Implementation findings (found by the live coverage test)
- **COGS picks the largest candidate across tags**, not the first: CAT's `CostOfGoodsAndServicesSold` is a $49M sub-item, `CostOfRevenue` ($44.8B) is the total.
- **`ProfitLoss` is a fallback for net income** (CAT FY2025: `NetIncomeLoss` exists only in the DEF 14A proxy, which is ignored).
- **FY periods require a 10-K row.** 10-Qs carry trailing-12-month rows (AMZN) that otherwise look like fiscal years.
- **Non-controlling interest** = (`MinorityInterest` or `NonredeemableNoncontrollingInterest`) + redeemable/mezzanine NCI (UBER: 0.877B + 0.165B).
- **`LongTermDebt` (total) minus only its current portion** (`LongTermDebtCurrent`), not commercial paper.
- **SIC routing verified:** AAPL 3571, XOM 2911, JPM 6021 and SOFI 6199 (both -> residual_income), GOOGL 7370.
- **XOM** resolves to legacy CIK 34088 via `app/data/overrides.py`, but its last filing there is 2026-05-04, so `stale_filing` fires: new filings are under the holdco CIK and have no XBRL financials yet.
- XOM FY2023 revenue: FY (344.6B) vs sum of quarters (339.5B) differ by 1.5% (restatement vintages).

## Financials block (`Fundamentals.financials`, phase 5; only when `sector_model == "residual_income"`)
Per FY (last 10) plus TTM, USD (shares in units). Routing by SIC: 6000-6399 and 6700-6799 except 6798, plus 6200-6299 (SCHW is 6211; JPM/BAC/COF 6021, SOFI 6199). Insurers (63xx) also route here today.

| field | tags (first found wins, per period) | notes |
|---|---|---|
| `equity_common` | `StockholdersEquity` (existing balance fallback) minus `PreferredStockValue` / `PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount` | `StockholdersEquity` is parent-only, so NCI is already excluded (not subtracted twice) |
| `tangible_equity` | `equity_common` - `Goodwill` - `IntangibleAssetsNetExcludingGoodwill` / `FiniteLivedIntangibleAssetsNet` | null if neither goodwill nor intangibles is reported; one missing counts as 0 |
| `net_income_common` | `NetIncomeLossAvailableToCommonStockholdersBasic/Diluted`, else `NetIncomeLoss`/`ProfitLoss` minus preferred dividends (`PreferredStockDividendsIncomeStatementImpact`, `DividendsPreferredStock[Cash]`), else `NetIncomeLoss` | |
| `diluted_shares` | same as FCFF (basic fallback); rescaled like FCFF | TTM = latest YTD weighted average |
| `buybacks` | `PaymentsForRepurchaseOfCommonStock` | positive = cash spent |
| `dividends_common` | `PaymentsOfDividendsCommonStock`, `PaymentsOfOrdinaryDividends`, `PaymentsOfDividends`, `DividendsCommonStockCash` | BAC resolves to null (no usable FY rows) |
| optional `nii`, `provision`, `deposits`, `loans` | `InterestIncomeExpenseNet`; `ProvisionForLoanLeaseAndOtherLosses`, `ProvisionForCreditLosses`, `CreditLossExpenseReversal`, `ProvisionForLoanAndLeaseLosses`; `Deposits`; `LoansAndLeasesReceivableNetReportedAmount`, `...NetOfDeferredIncome`, `FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss` | patchy (loans null for all five tickers, provision null for BAC/SCHW/COF/SOFI); never fatal, never a valuation input |

TTM = last FY + current-year YTD - prior-year YTD (flows; cash-flow items are YTD-only in 10-Qs); balance items at the latest 10-Q date.
Flags: `ri_no_ni` (critical: latest FY has no NI to common), `ri_equity_negative` (critical: latest common equity missing or <= 0), `ri_few_years` (warn: fewer than 3 FY with both NI and equity). These tags are excluded from `quality.tags_used` / `tag_fallback`. `NORMALIZER_VERSION` = 10.
