# Spec: Phase 1 – Data Layer

Status: draft. Scope: `app/data/*` and its tests. No API, engine or UI work. Context: [data-layer](../architecture/data-layer.md), [sources](../data/sources.md), [tag-mapping](../data/tag-mapping.md) (verified against 15 live tickers on 2026-11-20).

Public entry points (everything else is internal):
```python
get_fundamentals(ticker: str, *, refresh: bool = False) -> Fundamentals
get_prices(ticker: str, *, refresh: bool = False) -> PriceHistory
get_macro() -> Macro
compute_beta(ticker: str, *, years: int = 5) -> BetaResult
historical_multiples(ticker: str) -> list[MultiplePoint]
```

## 1. Data model (`app/data/models.py`, pydantic v2)

Units: all money in **USD, whole dollars** (floats; no scaling to millions); shares in **units of shares**; rates/ratios as decimals (0.21 = 21%). Missing value = `None`, never 0. Dates are `datetime.date` (ISO in JSON).

```python
class Period(BaseModel):
    start: date | None          # None for instants (balance sheet)
    end: date
    kind: Literal["FY", "Q"]    # Q includes derived Q4
    fiscal_year: int            # see §3.6
    fiscal_quarter: int | None  # 1..4, None for FY
    filed: date                 # latest filing date of any fact feeding this period
    derived: bool = False       # True for Q4 and cash-flow quarters from YTD diffs

class IncomeStmt(BaseModel):    # duration items
    revenue, cogs, gross_profit, ebit, da, sbc, interest_expense,
    pretax_income, income_tax, net_income, diluted_shares: float | None
    # gross_profit = revenue - cogs (computed); diluted_shares = weighted average

class BalanceSheet(BaseModel):  # instant items
    cash, short_term_investments, debt_current, debt_noncurrent, finance_leases,
    operating_leases, total_assets, total_liabilities, equity, nci,
    current_assets, current_liabilities: float | None
    # properties: total_debt = debt_current + debt_noncurrent (finance leases excluded; see §3.5)
    #             cash_and_investments = cash + short_term_investments

class CashFlow(BaseModel):      # duration items
    cfo, capex, fcf: float | None   # capex stored POSITIVE (outflow); fcf = cfo - capex

class PeriodData(BaseModel):
    period: Period
    income: IncomeStmt
    balance: BalanceSheet
    cashflow: CashFlow

class Quality(BaseModel):
    flags: list[Flag]                         # §6
    tags_used: dict[str, str]                 # canonical field -> tag used for latest FY

class Fundamentals(BaseModel):
    ticker: str; cik: int; name: str
    fiscal_year_end_month: int                # 1..12, from latest FY end
    currency: Literal["USD"] = "USD"
    sector: str | None; industry: str | None  # yfinance
    sic: int | None                           # EDGAR submissions
    sector_model: Literal["fcff", "residual_income", "unsupported"]
    annual: list[PeriodData]                  # oldest->newest, up to 10 FY
    quarterly: list[PeriodData]               # oldest->newest, up to 20 quarters, incl. derived Q4
    ttm: PeriodData | None                    # income+cashflow summed over last 4 quarters; balance = latest quarter
    shares_outstanding: float | None          # latest dei cover-page count
    shares_outstanding_date: date | None
    latest_filing: date                       # max `filed` seen; drives refresh
    quality: Quality
    as_of: datetime                           # when normalised
```
`sector_model`: `unsupported` if SIC 6798 (REIT); `residual_income` if SIC 6000-6399 or 6700-6799; else `fcff`. SIC from `https://data.sec.gov/submissions/CIK##########.json` (`sic`), one extra request.

Prices/macro:
```python
class PriceHistory(BaseModel):
    ticker: str
    bars: list[Bar]            # Bar(date, open, high, low, close, adj_close, volume), daily, up to 10y
    splits: list[tuple[date, float]]
    dividends: list[tuple[date, float]]
    last_price: float; last_date: date
    sector: str | None; industry: str | None; market_cap: float | None

class Macro(BaseModel):
    rf_10y: float; rf_date: date                  # FRED DGS10 / 100
    erp: float; erp_year: int                     # Damodaran implied ERP
    industry: dict[str, IndustryRow]              # Damodaran name -> beta (unlevered), margins, EV/EBITDA, PE, etc.

class BetaResult(BaseModel):
    raw: float; adjusted: float; r2: float; n_obs: int
    window: tuple[date, date]; method: str        # "weekly_vs_SPY_5y"
```

## 2. Modules (`app/data/`)

| File | Functions |
|---|---|
| `models.py` | pydantic models above |
| `cache.py` | `db() -> sqlite3.Connection` (WAL, creates schema), `get_raw(key) / put_raw(key, bytes, meta)`, `is_fresh(kind, key) -> bool` |
| `edgar.py` | `resolve_ticker(ticker) -> CikInfo`; `fetch_companyfacts(cik, *, refresh=False) -> dict`; `fetch_submissions(cik) -> dict`; internal `_get(url)` with UA header, 0.12s min spacing (token bucket, <=8 req/s), retry 3x exp backoff on 429/5xx |
| `normalize.py` | `normalize(facts: dict, *, ticker, cik, sic) -> Fundamentals` and pure helpers: `extract_facts(facts) -> DataFrame`, `dedupe(df)`, `build_annual(df)`, `build_quarterly(df)`, `build_ttm(quarterly)`, `pick_tag(field, period)`, `validate(f) -> list[Flag]`. **No I/O.** |
| `prices.py` | `get_prices(ticker, *, refresh=False)`, `get_spy()`; wraps `yfinance.Ticker.history(auto_adjust=False, actions=True)`; also `info` for sector/industry/market_cap |
| `macro.py` | `get_macro()`, `fetch_fred_dgs10()`, `load_damodaran() -> (erp, industry_table)` from CSVs in `data/damodaran/` |
| `beta.py` | `compute_beta(ticker, years=5)` |
| `multiples.py` | `historical_multiples(ticker)` |
| `service.py` | `get_fundamentals(...)` orchestrator: resolve -> cache check -> fetch -> normalize -> store -> return |
| `errors.py` | exceptions (§7) |

Config via env/consts in `app/config.py`: `SEC_USER_AGENT` (required env, no default personal data; dev default `valuations-research-tool contact@example.com` is for tests only), `DATA_DIR` (default `data/`). (Superseded: typed settings in `app/core/settings.py`, #39; `FRED_API_KEY` was removed because the FRED CSV endpoint needs no key.)

## 3. Normalization algorithm (`normalize.py`)

Input: raw companyfacts JSON. Only `us-gaap` and `dei` namespaces.

### 3.1 Extract
Flatten every fact of every tag in the mapping table into rows `(tag, unit, start, end, val, filed, form, accn)`. Keep only units `USD`/`shares`, only forms `10-K, 10-K/A, 10-Q, 10-Q/A`. **Ignore `fy`/`fp`/`frame`** (they describe the filing, not the period).

### 3.2 Dedupe
Key `(tag, start, end)`; keep the row with max `filed` (ties: prefer `10-K/A` > `10-K` > `10-Q`). Record `filed` on the row. This yields restated and split-adjusted values (NVDA 10:1 split; JNJ/UBER restatements).

### 3.3 Classify periods
`days = end - start`. Durations: quarter 80-100d (`Q`), 6M 170-195d (`H1`), 9M 260-285d (`M9`), year 350-380d (`FY`). Anything else dropped. Instants (`start` null) are balance-sheet points.

### 3.4 Field pick
For each canonical field and each period, iterate the ordered tag list from [tag-mapping](../data/tag-mapping.md); first tag with a row for that exact (start,end) wins; record in `tags_used` for the latest FY. Multi-component fields (`debt_*`, leases, `cash_and_investments`) follow the composite rules in tag-mapping/§3.5. Derived fallbacks: `ebit = pretax_income + interest_expense` (flag `ebit_derived`); `total_liabilities = L&E - equity - nci` when `Liabilities` missing; `equity = StockholdersEquityIncludingNCI - nci`; `gross_profit = revenue - cogs`; `fcf = cfo - capex`.

### 3.5 Balance sheet composites
- `debt_noncurrent`: first present of `LongTermDebtNoncurrent`, `LongTermDebtAndCapitalLeaseObligations`; if only `LongTermDebt` (total, e.g. TSLA) then `LongTermDebt - debt_current`.
- `debt_current`: `DebtCurrent` alone if present, else sum of the present of {`LongTermDebtCurrent` or `LongTermDebtAndCapitalLeaseObligationsCurrent`, `ShortTermBorrowings`, `CommercialPaper`}.
- `finance_leases`: `FinanceLeaseLiability`, else Current+Noncurrent; if debt used a "...AndCapitalLease" tag, the value is informational only (flag `finance_leases_in_debt`).
- `operating_leases`: `OperatingLeaseLiability`, else Current+Noncurrent.
- `short_term_investments`: first of `MarketableSecuritiesCurrent`, `ShortTermInvestments`, `OtherShortTermInvestments`.

### 3.6 Annual
Every `FY`-class duration period = one annual row (income/cash-flow); balance fields taken at the same `end` (exact match, else nearest instant within 7 days). `fiscal_year = end.year - 1 if end.month <= 2 else end.year` (retailers ending late Jan/early Feb: WMT 2026-01-31 and HD 2026-02-01 -> 2025; AAPL 2025-09-27 -> 2025). Label only; ordering always uses `end`. Keep last 10.

### 3.7 Quarterly
1. Flow items from 10-Q: quarter-class durations give Q1..Q3 directly for the income statement.
2. Cash-flow items are YTD only: `Q1 = H1_Q1`, `Q2 = H1 − Q1`, `Q3 = M9 − H1`, all `derived=True`.
3. **Q4** = FY − M9 (M9 must share the FY `start` ±3d); if M9 missing, FY − (Q1+Q2+Q3). Income: also valid when Q-class row for Q4 exists (rare) -> prefer reported. `derived=True`; `filed` = FY `filed`.
4. Quarter number = ordinal of `end` within the fiscal year (fiscal year start from the FY row's `start`).
5. Instants: balance rows at every 10-Q/10-K `end`; Q4 balance = FY-end balance.
6. If a Q4 cannot be formed (missing FY or YTD), omit that quarter and flag `quarter_gap:<end>`.
7. **Weighted-average shares are not subtractable like flows**: approximate Q4 `diluted_shares = 4·FY − Q1 − Q2 − Q3` and flag `q4_shares_approx`.

### 3.8 TTM
Last 4 consecutive quarters ending at the latest quarter (gap of 80-100d between ends; else `ttm=None`, flag `ttm_unavailable`). Income and cash-flow = sum (shares = mean of the 4); balance = latest quarter. If the latest period is an FY (Q4 just filed) TTM = FY. `period.kind="Q"`, `fiscal_quarter` = latest's.

### 3.9 Current share count
`dei:EntityCommonStockSharesOutstanding`: rows with the max `end`, sum across rows of the same `end` (multi-class), flag `multi_class_shares` if >1.

## 4. SQLite schema (`data/cache.db`) and cache policy

```sql
CREATE TABLE company (ticker TEXT PRIMARY KEY, cik INTEGER NOT NULL, name TEXT, sic INTEGER,
                      resolved_at TEXT NOT NULL);
CREATE TABLE raw_cache (key TEXT PRIMARY KEY,              -- 'companyfacts:<cik>', 'submissions:<cik>', 'tickers'
                        path TEXT NOT NULL, etag TEXT, fetched_at TEXT NOT NULL, latest_filed TEXT);
CREATE TABLE fundamentals (ticker TEXT PRIMARY KEY, payload TEXT NOT NULL,   -- Fundamentals JSON
                           latest_filing TEXT NOT NULL, normalizer_version INTEGER NOT NULL, as_of TEXT NOT NULL);
CREATE TABLE period (ticker TEXT, kind TEXT, end TEXT, fiscal_year INT, fiscal_quarter INT, filed TEXT,
                     derived INT, data TEXT NOT NULL, PRIMARY KEY (ticker, kind, end));  -- queryable copy for multiples/peers
CREATE TABLE price_bar (ticker TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, adj_close REAL,
                        volume REAL, PRIMARY KEY (ticker, date));
CREATE TABLE price_meta (ticker TEXT PRIMARY KEY, splits TEXT, dividends TEXT, sector TEXT, industry TEXT,
                         market_cap REAL, fetched_at TEXT NOT NULL);
CREATE TABLE macro (key TEXT PRIMARY KEY, value REAL, as_of TEXT, fetched_at TEXT);   -- 'rf_10y', 'erp'
CREATE TABLE damodaran_industry (name TEXT PRIMARY KEY, data TEXT NOT NULL, year INT);
```
Raw companyfacts JSON files: `data/raw/companyfacts/CIK##########.json` (not in git; add `data/` to `.gitignore`).

**Refresh policy**
- Ticker map: refresh weekly (or on miss).
- Fundamentals: `get_fundamentals` returns the cached row if `normalizer_version` matches and the raw file is fresh. Freshness check = at most once per 24h per ticker, re-fetch `companyfacts` (one request; the file is the only way to see `filed`) and compare `max(filed)` with `latest_filing`; if equal, update `fetched_at` only; if newer, renormalize. Within 24h serve cache. `refresh=True` forces refetch. Bump `NORMALIZER_VERSION` to invalidate normalised rows without refetching (re-run `normalize` on the raw file).
- Prices: refetch if `last_date` < last NYSE trading day and fetched > 1h ago during weekdays; otherwise cached. Incremental append from `last_date − 5d` (overlap catches adjustment changes; if a split/dividend appears in the overlap -> full refetch, since `adj_close` shifts).
- FRED rf: daily. Damodaran: files in `data/damodaran/`, loaded at startup; `erp_year` shown; flag `macro_stale` if > 15 months old.
- Stale-on-error: if a refresh fails and a cache exists, return cache and add flag `stale_data:<source>` (never raise).

## 5. Prices, macro, beta, multiples

**Prices (`prices.py`)**: `yf.Ticker(t).history(period="10y", auto_adjust=False, actions=True)`; store raw close and `Adj Close`. Use `adj_close` for returns/beta, `close` for point-in-time multiples. Dividends/splits from `actions`. `last_price` = last close. Empty frame or exception -> `PriceUnavailable`. yfinance sector/industry via `.info`; failure leaves None (non-fatal).

**Macro (`macro.py`)**: FRED CSV endpoint `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10` (no key needed; skip blank/`.` rows, take last, `/100`). Damodaran: user drops `ctryprem`/`implprem` ERP and industry tables (`betas.xls`, `margin.xls`, `vebitda.xls`, `pe.xls`) converted to CSV in `data/damodaran/` (script `scripts/update_damodaran.py` is optional/manual). `get_macro` raises `MacroUnavailable` only if both rf and cache are absent; erp falls back to a constant 0.045 with flag `erp_default`.

**Beta (`beta.py`)**: weekly (Friday close) simple returns of stock `adj_close` and SPY over the last `years` (default 5, min 104 obs else fall back to monthly 5y, min 36 obs, else `InsufficientHistory`). OLS slope = `raw`; `adjusted = 0.67*raw + 0.33` (Blume); `r2`, `n_obs`. Align on common dates; drop NaN; winsorize returns at 1/99 pct. Beta is computed on demand from cached prices, not stored.

**Point-in-time multiples (`multiples.py`)**: one point per quarterly/annual filing date `d` = the period's earliest `filed` (keep `first_filed = min(filed)` per period during dedupe, alongside the latest-filed value).
1. TTM income/cash-flow = sum of the 4 latest quarters with `first_filed <= d`; balance = latest instant with `first_filed <= d`; shares = that period's `diluted_shares`.
2. Price = raw `close` on the first trading day >= `d`, multiplied by the cumulative split factor of splits dated after that day, so it matches split-adjusted share counts (companyfacts shares are restated to the latest split basis, e.g. NVDA).
3. v1 simplification: values are the latest restated ones (indexed by `first_filed`); flag `pit_uses_restated`. Exact as-reported values are a later upgrade (open question 3).
4. Output `MultiplePoint(date, price, market_cap, ev, pe, pb, ps, ev_sales, ev_ebitda, ev_ebit, ev_fcff)`; non-positive denominator -> `None` (n/m). EV = market cap + total debt + nci − cash_and_investments; operating/finance leases exposed separately for the engine to add.

## 6. Data-quality flags

```python
class Flag(BaseModel):
    code: str; severity: Literal["info","warn","critical"]; field: str | None; message: str; period: date | None
```
| Code | Severity | Trigger |
|---|---|---|
| `tag_fallback` | info | non-first tag used for latest FY (e.g. `revenue:Revenues`) |
| `ebit_derived` | warn | EBIT from pretax + interest (XOM, JNJ) |
| `da_partial` | warn | only `Depreciation` found (MSFT) |
| `sbc_missing` | warn | no SBC tag (XOM) |
| `interest_missing` | info | no interest expense for latest FY (AAPL, CAT) |
| `shares_basic_fallback` | warn | basic instead of diluted (XOM) |
| `finance_leases_in_debt` | info | debt tag includes capital leases |
| `q4_derived`, `q4_shares_approx` | info | Q4 computed |
| `quarter_gap:<end>`, `ttm_unavailable` | warn | a quarter or TTM not formable |
| `bs_imbalance` | warn | `|assets − liabilities − equity − nci| > 1%` of assets (latest FY and TTM balance) |
| `gp_mismatch` | info | reported GrossProfit vs revenue − cogs differs > 1% |
| `multi_class_shares` | info | summed multiple share classes |
| `stale_data:<source>` | warn | refresh failed, serving cache |
| `stale_filing` | warn | latest 10-Q older than 140 days |
| `cik_no_financials` | critical | resolved CIK has no `Assets`/`Revenues` (XOM holdco issue) |
| `sector_unsupported` | critical | `sector_model == unsupported` or financial (phase 1: flagged, still returned) |
| `macro_stale`, `erp_default` | warn | see §5 |
| `pit_uses_restated` | info | multiples use latest restated values |

Critical fields for the DCF (`revenue`, `ebit`, `da`, `capex`, `diluted_shares` or `shares_outstanding`, `cash`, `total_debt`, `equity`) missing in latest FY -> `critical` flag `missing:<field>`. The model keeps `None`; consumers must check flags.

## 7. Error handling

Exceptions (`app/data/errors.py`), all subclass `DataError(code, message)`: `TickerNotFound`, `EdgarUnavailable`, `NoFinancials` (CIK has no usable facts, e.g. foreign filer/20-F), `PriceUnavailable`, `MacroUnavailable`, `InsufficientHistory`. API layer (phase 2) maps them to 404/502/422. Rules: never return 0 for a missing field; never raise for partial data (flag instead); network errors fall back to cache with `stale_data`; EDGAR 429/403 -> backoff, then `EdgarUnavailable` if no cache; UA missing -> fail fast at startup. Log fetches (url, status, ms) at INFO.

## 8. Test plan

Unit tests (`tests/data/`, fixtures = trimmed JSON, no network):
- dedupe keeps latest `filed`; ignores `fy/fp`; drops 8-K/DEF 14A rows.
- Period classification incl. 52/53-week (AAPL 27-Sep-2025, JNJ 28-Dec-2025).
- Q4 = FY − 9M; cash-flow quarters from YTD differences; missing M9 fallback; gap flag.
- TTM sum; TTM from FY when Q4 latest; gap -> None.
- Tag stitching across periods (NVDA `RFCWC` -> `Revenues`; AMZN capex `PaymentsToAcquirePPE` -> `ProductiveAssets`).
- Debt composites: NVDA (DebtCurrent+CP no double count), TSLA (total LTD only), KO (AndCapitalLease).
- Splits: NVDA diluted shares consistent across history (25.07B not 2.507B).
- Beta against synthetic series (known slope), PIT multiples with synthetic prices and a fake split.
- Cache: freshness logic, `normalizer_version` bump re-normalizes from raw; stale-on-error.

**Coverage test** (`tests/data/test_coverage.py`, marked `network`, run manually / nightly; fixtures cached under `tests/fixtures/companyfacts/`, refreshed with `scripts/refresh_fixtures.py`). Tickers: AAPL MSFT NVDA AMZN KO XOM JNJ WMT HD CAT NFLX UBER TSLA JPM SOFI. Emits a coverage table (ticker × field -> tag/derived/missing) and a markdown report to `data/coverage_report.md`. Pass criteria:
1. All 13 non-financials: `annual` has >= 8 FY rows; `quarterly` >= 16; `ttm` not None; latest FY end within 400 days of today.
2. Non-financials: `revenue, ebit, da, capex, cfo, net_income, cash, equity, total_debt, shares_outstanding` non-None for latest FY and TTM, except documented gaps: XOM/JNJ `ebit` via derivation, XOM `sbc` None, MSFT `da_partial`. Documented gaps must carry the matching flag; any other missing -> test fails.
3. Last 4 FY: `|assets − liabilities − equity − nci| ≤ 1%` of assets for all 13; no `bs_imbalance`.
4. Revenue − cogs within 1% of reported `GrossProfit` where reported.
5. Q1+Q2+Q3+Q4 income fields == FY (tolerance 0.5%) for the last 3 FY (by construction; catches mixing bugs). Cash-flow likewise.
6. TTM revenue within 2% of the sum of the 4 quarters and within 25% of latest FY (sanity).
7. JPM, SOFI: `sector_model == residual_income`, flag `sector_unsupported`/financial present, no exception, no zero-filled fields.
8. XOM resolves to financial data (CIK follow works) or returns `cik_no_financials` critical.
9. No field equals exactly 0.0 where None is correct (spot check: no 0 for `sbc` XOM).
10. Whole run: <= 8 req/s, one request per ticker (+1 submissions), < 60s uncached.

## 9. Task breakdown (copy into roadmap)

- [ ] **1.1 Models + config + errors**: `models.py`, `errors.py`, `config.py`. *Accept:* models import, JSON round-trip test, `SEC_USER_AGENT` missing -> clear startup error.
- [ ] **1.2 Cache layer**: `cache.py` schema creation, raw file store, freshness API. *Accept:* schema created idempotently; unit tests for TTL and version bump.
- [ ] **1.3 Ticker -> CIK + EDGAR client**: `edgar.py` with rate limiter, retry, `resolve_ticker`, `fetch_companyfacts`, `fetch_submissions`. *Accept:* AAPL -> 320193; unknown -> `TickerNotFound`; limiter test <= 8 req/s; XOM holdco CIK detected (`cik_no_financials`) with follow-up behaviour documented in open question.
- [ ] **1.4 Extract + dedupe + period classification**: *Accept:* §8 unit tests for dedupe, durations, 52/53-week.
- [ ] **1.5 Tag mapping + field pick + composites**: encoded as data (dict in `normalize.py`) matching tag-mapping.md. *Accept:* stitching + debt composite tests; `tags_used` populated.
- [ ] **1.6 Annual, quarterly (incl. Q4, CF YTD diffs), TTM**: *Accept:* Q4/TTM unit tests; AAPL quarterly shows Q4 FY2025 revenue = FY − 9M exactly.
- [ ] **1.7 Validation + flags**: §6 flag set. *Accept:* each flag has a triggering test; flags deterministic.
- [ ] **1.8 `service.get_fundamentals`** with cache + refresh policy + sector_model. *Accept:* second call makes zero HTTP calls within 24h; `refresh=True` refetches; new `filed` triggers renormalize; offline falls back to cache with `stale_data`.
- [ ] **1.9 Prices**: `prices.py` incl. incremental refresh and split-overlap rule. *Accept:* AAPL 10y bars cached; second call no network; split in overlap triggers full refetch (mocked).
- [ ] **1.10 Macro**: FRED rf, Damodaran CSV loader, ERP/industry table. *Accept:* rf in (0, 0.15); ERP loaded; missing CSV -> `erp_default` flag.
- [ ] **1.11 Beta**: *Accept:* synthetic known beta ±0.01; AAPL beta in (0.7, 2.0) with n_obs >= 200; adjusted formula test.
- [ ] **1.12 Point-in-time multiples**: *Accept:* synthetic test, no look-ahead (value at `d` unchanged when later filings are added); AAPL series has >= 30 points with sane P/E (5-100).
- [ ] **1.13 15-ticker coverage test + report**: §8 criteria 1-10. *Accept:* passes; `coverage_report.md` generated and committed to `docs/data/` summary if gaps changed.

## 10. Open questions (unverified)

1. **MSFT D&A**: only `Depreciation` (34.3B FY26) exists in companyfacts; unverified whether this equals cash-flow "depreciation, amortization and other". Check against the 10-K cash-flow statement.
2. **XOM CIK**: ticker map points to new holdco CIK 2115436 (no financials); legacy CIK 34088 holds the data (fetched manually). Need a rule: manual override table (`app/data/overrides.py`: `XOM -> 34088`) vs. auto-follow via `submissions` `formerNames`/successor. Unverified how other re-orgs (e.g. future holdcos) appear.
3. **Q4 and PIT with original-filed values**: companyfacts only returns every filed value; confirmed restatements exist (JNJ, UBER) and split-restated shares (NVDA). §5 v1 uses restated values with a flag; true as-reported PIT needs picking by `filed <= d` per period — feasible from the same JSON but not designed here.
4. **Long-term investments** (AAPL/MSFT non-current marketable securities) excluded from cash: valuation impact for AAPL is large (~$80-100B); decide in engine (phase 2).
5. **Lease treatment**: operating leases kept separate; engine decides whether debt-like. Interest expense is then also incomplete (AAPL none after FY2023).
6. **SOFI/JPM `sector_model`**: SIC-based routing is unverified; SOFI SIC (6199?) was not fetched. Verify via submissions endpoint.
7. **Damodaran file formats**: not fetched/verified; the manual CSV layout is assumed.
8. **yfinance and FRED**: not exercised in this research; FRED CSV endpoint and yfinance `.info` stability unverified.
9. Weighted-average share handling for Q4 (§3.7) is an approximation; validate against reported Q4 EPS for a few tickers.
10. Dual-class issuers (GOOGL, BRK, META): dei share rows not tested (none in the 15); suggest adding GOOGL to the test set.

## 11. Implementation notes (deviations found while building, 2026-11-20)
- **Yahoo `Close` (auto_adjust=False) is already split-adjusted.** §5 step 2 (multiply price by later splits) was wrong. Instead, each period's `diluted_shares` is scaled by splits dated after the filing that reported it (`Period.shares_filed`, the share row's own filing, not `Period.filed`).
- **`Period.first_filed` = earliest filing in which any core tag reported the period end**, not the picked tag's first filing (AAPL 2018: the picked revenue tag only appears in 2019 comparatives).
- **Near-duplicate periods merge:** comparatives in later filings start a day off; rows with the same end and start within 3 days are one period.
- **Q4 `diluted_shares` = FY weighted average** (flag `q4_shares_approx`); the 4·FY−Q1−Q2−Q3 formula mixes split bases.
- **Quarterly history is 40 quarters** (not 20) for 10-year multiples.
- **COGS = largest candidate across tags; net income falls back to `ProfitLoss`; FY periods require a 10-K row.** See tag-mapping.md.
- **FRED stalls on custom User-Agent headers**; use httpx's default.
- Open question 6 resolved: SOFI SIC 6199, JPM 6021 -> `residual_income`. Open question 2 resolved by ADR 010.
