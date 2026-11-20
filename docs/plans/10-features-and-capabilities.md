# 10 — New features and capabilities

> **Tracking issue:** [#208](https://github.com/yalicohen12/Mosa/issues/208) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

**TL;DR**
1. Mosa's moat is a pure, vectorised valuation engine (`dcf_core`, `montecarlo.run`) plus field-level provenance (`default_provenance`). Every new feature should reuse those rather than add new math. LLMs explain the numbers; they never produce them.
2. The highest-leverage new primitive is an **`AssumptionPatch`**: a typed, validated list of edits to `Assumptions`. One primitive serves natural-language scenarios, macro stress tests ("2008-like"), the assumption challenger, shared links, saved scenarios and MCP agents.
3. Free SEC endpoints Mosa does not use yet (XBRL **frames**, **submissions**, Financial Statement **& Notes** data sets, Form 4, 13F) open up three cheap features nobody else at this price point has: **base-rate badges** on sliders, **restatement radar**, and **8-K red-flag events**.
4. **Mosa as an MCP server** ("value AAPL, P(value>price)?") is a 1–2 week build on the existing engine. It is the one distribution channel where a single-user self-hosted tool can stand out: existing EDGAR MCP servers return data, and Mosa would return a valuation with a probability distribution.
5. Ship order: Phase A (no-LLM, no-persistence wins: quality scores, Financials tab, base rates, provenance drill-down, MCP/CLI), Phase B (persistence-dependent workflow), Phase C (LLM layer behind a flag with a monthly budget cap), Phase D (coverage: REIT, ADR, segments). The top-15 table is at the end ([§9](#9-top-15-bets)).

Scope: this plan builds **beyond** `origin/docs/ideas:docs/roadmap/ideas.md`. It does not restate snapshots, "why did it move", watchlist, alerts, backtest, portfolio, screener, peer-implied expectations, fan chart or EV→equity waterfall. Where a feature here depends on one of those, it says so.

---

## Contents
- [0. Design principles specific to Mosa](#0-design-principles-specific-to-mosa)
- [1. Cross-cutting primitives](#1-cross-cutting-primitives)
- [2. AI / LLM features](#2-ai--llm-features)
- [3. Data and coverage](#3-data-and-coverage)
- [4. Analysis](#4-analysis)
- [5. Decision support](#5-decision-support)
- [6. Workflow](#6-workflow)
- [7. Education and provenance](#7-education-and-provenance)
- [8. Integrations (CLI, MCP, exports, imports)](#8-integrations-cli-mcp-exports-imports)
- [9. Top 15 bets](#9-top-15-bets)
- [10. Phasing](#10-phasing)
- [Appendix A: data sources and licences](#appendix-a-data-sources-and-licences)
- [Appendix B: LLM cost model](#appendix-b-llm-cost-model)

---

## 0. Design principles specific to Mosa

1. **Math stays in `app/engine/`.** Any feature that produces a number must go through `dcf_core`, `value`, `montecarlo.run`, `reverse.solve_all` or a new pure engine module with golden tests. This is already the rule for `app/api/routes.py` ("No valuation math here"). It now applies to the LLM layer too.
2. **Layering for new backend code: controller → service → repository.** Today the routes call data and engine modules directly, which is fine for the existing thin endpoints. New feature areas (persistence, filings, signals, LLM) get `app/api/<area>.py` (controller: HTTP only), `app/services/<area>.py` (orchestration), `app/store/<area>_repo.py` (SQLite). This avoids turning `routes.py` into a god module.
3. **Provenance is a feature, not metadata.** Every new derived number carries `{source, tag, accession, period, filed}` or `{formula, inputs[]}`. The UI shows it, the LLM cites it, and exports embed it.
4. **Free data only, with honest licences.** SEC/FRED/Treasury data is public domain (US government works; FRED has a few third-party-copyrighted series, see Appendix A). yfinance wraps Yahoo's unofficial endpoints, which Yahoo's terms limit to personal use. So any feature that **publishes** prices (public links, embeds, static exports) must share assumptions and Mosa outputs, not raw Yahoo price series.
5. **Single user, self-hosted.** No accounts, no SaaS billing. LLM features use the owner's own `MOSA_LLM_API_KEY`, are off by default, and run under a hard monthly budget.
6. **No `any` in TS.** New API types go in `web/src/api/types.ts`. Fields that are discriminated unions (patch ops, event kinds) are typed as unions, not `Record<string, unknown>` blobs.

---

## 1. Cross-cutting primitives

These are not user features. Several features below depend on them, so they come first.

### 1.1 `AssumptionPatch` (engine) — P0, S

```python
# app/engine/patch.py
class PatchOp(BaseModel):
    field: Literal[...]                    # keyof Assumptions, generated from Assumptions.model_fields
    op: Literal["set", "add", "mul", "path_add", "path_set"]
    value: float | list[float]
    years: tuple[int, int] | None = None   # for path ops: apply only to years [a, b]

class AssumptionPatch(BaseModel):
    label: str
    ops: list[PatchOp]
    source: Literal["user", "stress", "llm", "link", "mcp"]
    rationale: str | None = None           # free text, never parsed for numbers

def apply_patch(a: Assumptions, p: AssumptionPatch) -> tuple[Assumptions, list[str]]:
    """Pure. Clamps to LIMITS, materialises growth_path when a path op is used, re-validates
    via Assumptions(**...). Returns (patched, warnings) e.g. 'ebit_margin_target clamped to 0.80'."""
```

- Endpoint: `POST /api/companies/{t}/patch` `{assumptions, patch}` → `{assumptions, warnings, valuation: ValuationResult, delta: {value_per_share, mos}}`.
- Frontend: `useAssumptions.applyPatch(patch)` in `web/src/store.ts` sets `scenario: 'custom'` and keeps a `patchStack` so the user can undo.
- Used by: NL scenarios (§2.4), stress tests (§4.6), challenger (§2.3), shared links (§6.6), MCP (§8.2), saved scenarios.

### 1.2 Persistence (`app/store/`) — P0, M
This is the ideas-doc prerequisite. Two additions beyond what that doc specifies:
- `llm_cache(key TEXT PK, model, input_hash, output_json, usage_json, created)`. Filings are immutable by accession number, so a 10-K digest is computed once and kept forever.
- `llm_usage(month, input_tokens, output_tokens, cache_read_tokens, usd)` for the budget guard (§2.0).
- `events(cik, kind, accession, date, payload_json)` for 8-K / Form 4 / restatement events (§4.4, §4.5, §6.3).

### 1.3 SEC client extension (`app/data/edgar.py`) — P0, S
Add three fetchers to the existing EDGAR client, reusing its User-Agent and the 10 req/s limiter:
- `submissions(cik)` → `https://data.sec.gov/submissions/CIK##########.json` (recent filings with form type, 8-K item codes, accession, primary doc).
- `frame(tag, unit, period)` → `https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/{unit}/{CY2025 | CY2025Q3 | CY2025Q3I}.json`. One value per filer for that period: a cross-section of every US filer in one request.
- `filing_doc(cik, accession, name)` → `https://www.sec.gov/Archives/edgar/data/{cik}/{acc_nodash}/{name}`.

Caching: submissions TTL 1h, frames TTL 7d (keyed by tag+period), archives forever.

---

## 2. AI / LLM features

### 2.0 Architecture: "LLM as narrator, Python as calculator"

```
                ┌──────────── app/services/ai.py ────────────┐
 UI / MCP ─►  controller ─► build FACTS (Python, engine) ─► prompt ─► LLM ─► structured output
 (app/api/ai.py)              │                                           │
                              └─ facts_hash ─► llm_cache ◄────────────────┤
                                                                          ▼
                                       guard.py: schema validation (Pydantic, strict)
                                                 numeric-claim check (every number in prose ∈ FACTS ± rounding)
                                                 patch ops ─► apply_patch ─► engine recomputes
```

Rules:
1. **The model sees facts and returns structure.** Facts are a JSON payload built by Python (ValuationResult, provenance, history, tornado, reverse-DCF breakevens, base rates). Output uses structured outputs (`output_config.format` with a JSON schema generated from Pydantic) or a `strict: true` tool.
2. **Numbers in prose are slots.** Explanations are written as `"Value is {{value_per_share}}, {{mos_pct}} below price…"`. `guard.render()` fills the slots from FACTS. A regex pass then rejects any remaining literal number that is not in FACTS (allowing years, item numbers and percentages that round-match). On failure: one retry with the error, then fall back to a template-only explanation.
3. **Suggestions are patches.** When the model proposes a number (the challenger, NL scenarios), it returns an `AssumptionPatch`. Python clamps it to `LIMITS`, the engine values it, and the UI shows the engine's result. The model never states the resulting value.
4. **Off by default.** `MOSA_LLM=1` and `MOSA_LLM_API_KEY` must both be set. `MOSA_LLM_BUDGET_USD=10` per month is enforced from `llm_usage` before each call (estimated with `count_tokens`) and after (actual `response.usage`). The UI shows "AI off" chips, never broken buttons.
5. **Model routing** (current LLM models; prices per 1M tokens input/output):
   - Classification / diff triage / NL→patch: **small model** (`<small-model-id>`, $0.10/$0.50).
   - Filing digests, explanations: **mid-tier model** (`<mid-model-id>`, $2/$10).
   - Assumption challenger, thesis extraction, "ask Mosa" tool loop: **frontier model** (`<frontier-model-id>`, $4/$20, effort `medium`).
   - Nightly watchlist digests via the **Batch API** (50% off). Long filing text marked with `cache_control` (1h TTL) so follow-up questions on the same filing hit the cache.
   - On `stop_reason == "refusal"`, fall back to the template path. frontier model/mid-tier model requests set server-side `fallbacks: "default"`.
6. **Files:** `app/llm/client.py` (SDK wrapper, budget guard, usage logging), `app/llm/guard.py`, `app/llm/prompts/*.md` (versioned; the prompt version is part of the cache key), `app/llm/schemas.py`, `app/services/ai.py`, `app/api/ai.py`.

### 2.1 Filing digest (10-K / 10-Q / 8-K Ex-99.1) — P1, M
**User value:** "What changed in this business since I last looked?" in 60 seconds, with quotes linked to the filing.
**How:**
- `app/filings/sections.py` fetches the primary HTML doc from `submissions` and splits it into Items (1, 1A, 7, 7A for 10-K; Part I Item 2 and Part II Item 1A for 10-Q). Use heading regexes plus the table of contents. Fallback: the whole document, flagged `section_parse: fallback`.
- mid-tier model with `document` blocks and **citations enabled**. Output: `{headline, what_changed[], risks_new[], guidance[], numbers_mentioned[]}`. Each item carries citation spans. `numbers_mentioned` is cross-checked against companyfacts for the same period; a mismatch is flagged "management number differs from XBRL".
- Endpoint: `GET /api/companies/{t}/filings/{accession}/digest`. UI: new **Filings** tab with a list from `submissions`; each row expands to show the digest with "open in EDGAR" links.
**Data:** EDGAR Archives (public domain). **Cost:** 10-K Items 1+1A+7 ≈ 60–90k tokens → ≈ $0.15–0.21 on mid-tier model, ≈ $0.08–0.11 via batch. Cached forever by accession.

### 2.2 "Explain this valuation" — P1, S (after 2.0)
**User value:** A plain-English paragraph per tab: why value is $147, what drives it, what the price implies.
**How:** FACTS = `ValuationResult` (bridge, terminal info, `tv_share`), `default_provenance`, top 3 tornado rows, reverse-DCF implied growth/margin, `scenario_values`. mid-tier model writes slotted prose (§2.0 rule 2). Three fixed sections: *What you are assuming*, *What the price assumes*, *What would change my mind* (from the breakevens). There is also a template-only renderer with no LLM, so the feature degrades to useful text when AI is off.
**Endpoint:** `POST /api/companies/{t}/explain` `{assumptions, mc?: MCResult}`. **Cost:** ~8k in / 800 out ≈ $0.024. **UI:** "Explain" button in `ValuationSummary` (`web/src/components/Results.tsx`), rendered in a side drawer.

### 2.3 Assumption challenger — P1, M
**User value:** A sceptical second opinion: "Your 12% growth for 10 years exceeds what 96% of $300B+ companies achieved; your margin target is 4 pts above the 10-year peak."
**How:**
- FACTS: current assumptions vs history (5–10y from `history`), **base rates** (§4.1), peer reverse-DCF implied growth (ideas doc), MC tornado (which assumptions matter), and risk-factor excerpts (§2.5) when available.
- frontier model returns `Challenge[] = {field, severity, concern, evidence_refs: string[], suggested: PatchOp}`. `evidence_refs` must be keys in FACTS; the guard drops a challenge that cites nothing.
- Python applies each suggestion separately and shows **the engine's** Δvalue. The UI has an "apply" toggle per challenge (the patch stack from §1.1).
- A deterministic "lint" mode runs first and always runs (no LLM): rule checks such as margin target > max(history) + 5 pts, growth > base-rate P90, `terminal_growth` > T10YIE + 1 pt, `tv_share` > 80%, `sbc_treatment == "addback"` with SBC > 5% of revenue. The LLM layer adds narrative and catches the cases the rules miss.
**Cost:** ~25–35k in / 2–3k out ≈ $0.15–0.20 per run on frontier model.

```
┌ Challenges (3) ─────────────────────────────────────────────┐
│ ▲ high  Revenue growth y1 12%                                │
│   Base rate: 4% of US firms >$300B revenue grew >10%/yr      │
│   for 5y (SEC frames, 2010–2025). History: 3y CAGR 4.1%.     │
│   Suggest 7%   →  value $147 → $121 (engine)   [Apply]       │
│ ● med   Terminal value is 81% of EV                          │
│ ● low   SBC add-back with SBC = 6.2% of revenue              │
└──────────────────────────────────────────────────────────────┘
```

### 2.4 Natural-language scenarios — P1, S
**User value:** Type "margins compress like 2008 and rates go up 150bp" and get a scenario.
**How:** small model with a strict tool `make_patch(ops: PatchOp[], stress_refs: StressId[])`. The vocabulary is the `Assumptions` field list plus the named stress templates of §4.6 (`gfc_2008`, `rates_2022`, `covid_2020`, `stagflation_1974`, `dotcom_2001`). "Like 2008" resolves to the stress template computed **from this company's own FY2008→FY2009 data** (or the sector median from frames when the company lacks history). The LLM picks which template; Python computes the magnitudes.
**Endpoint:** `POST /api/companies/{t}/scenario/nl` `{text, assumptions}` → `{patch, interpretation: string, valuation}`. The interpretation is echoed back ("I read this as: EBIT margin −6.1 pts in years 1–2 (your FY09 drop), risk-free +1.5 pts") so the user can see what was understood.
**Cost:** ~3k in / 300 out ≈ $0.0005 on small model. Cheap enough to run on every keystroke-pause.

### 2.5 Thesis extraction from 10-K risk factors and MD&A — P2, M
**User value:** Turns a 40-page Item 1A into 5–8 checkable claims tied to metrics. These seed the ideas doc's "thesis tracker".
**How:** frontier model with structured outputs → `ThesisCandidate[] = {claim, kind: "bull"|"bear", metric: CanonicalField | null, direction, threshold?, horizon_quarters?, quote, citation}`. `metric` must be one of the canonical `Fundamentals` fields (revenue, ebit, fcf, capex, sbc, diluted_shares, ...), otherwise it is stored as a qualitative note. When the user accepts a candidate it becomes a tracker row; each new 10-Q evaluates it in Python.
**Risk-factor YoY diff** (cheap and high value): paragraph-level `difflib` between this year's and last year's Item 1A; only *added* and *materially changed* paragraphs go to small model for classification (`new_risk | expanded | softened | boilerplate`). This is typically a 2–8k token input.
**Cost:** thesis extraction ≈ $0.15; risk diff ≈ $0.001.

### 2.6 Earnings release digest (8-K Item 2.02, Ex-99.1) — P2, S
Free transcripts are not reliably available (paid APIs: FMP, Benzinga; ROIC.ai free tier exposes only the last 2 calls). The free substitute is the **press release in 8-K Ex-99.1**, filed within hours of the release and before the 10-Q. Digest it like §2.1 and extract `guidance[]` into a typed table (metric, low, high, period). This gives Mosa a free, citable "management guidance" series to compare against assumptions (§5.4). Optional paid-transcript adapter behind `MOSA_TRANSCRIPTS_PROVIDER`.

### 2.7 "Ask Mosa" (agentic Q&A over one company) — P2, M
A chat drawer on the Company page. A tool loop on the Messages API (frontier model) whose tools are **the same functions as the MCP server** (§8.2): `get_company`, `value`, `monte_carlo`, `reverse_dcf`, `relative`, `quality_scores`, `filing_digest`, `apply_patch`. The model answers only by calling tools; numbers in its answer go through the guard. Example: "What margin do I need for 20% upside if growth is 5%?" → `reverse_dcf` with a growth constraint. Cost ≈ $0.05–0.30 per question depending on tool calls.

### 2.8 Nightly AI digest for the watchlist — P3, S (after watchlist)
Batch API, small model or mid-tier model: for each watchlist ticker with a new filing or a >10% move in margin of safety, one paragraph, built from the "why did it move" attribution (ideas doc) plus §2.5 risk diffs. ≈ $0.01–0.05 per ticker per night with batch pricing.

---

## 3. Data and coverage

### 3.1 Financials tab (enable the disabled tab) — P0, M
The tab exists as a disabled button in `web/src/pages/Pages.tsx:91`. The normaliser already produces annual, quarterly (with derived Q4) and TTM data. Build:
- `GET /api/companies/{t}/financials?period=annual|quarterly|ttm&statement=income|balance|cashflow` → rows of canonical fields with `{value, tag, accession, filed, fallback: bool}` per cell (provenance, §7.3).
- UI: a statement grid with sticky first column, sparkline per row, common-size toggle (% of revenue / % of assets), YoY % toggle, and a cell click that opens the provenance popover. Data-quality flags (`data_quality`) mark cells in amber.

### 3.2 Quarterly view and TTM roll-forward — P1, S
Inside the Financials tab: a quarterly toggle, plus a "seasonality" mini-chart (each quarter's share of the fiscal year). It feeds earnings-day review (§6.3).

### 3.3 REIT model (FFO/AFFO) — P2, L
Today `_build` returns `unsupported` for REITs (`routes.py`). Plan:
- Data: `FFO = NetIncome + RealEstateDepreciation (DepreciationAndAmortization fallback) − GainOnSaleOfRealEstate + impairments`. Many REITs report FFO only in 8-K supplements, so compute from tags and flag `ffo_computed`. `AFFO ≈ FFO − recurring capex (PaymentsForCapitalImprovements) − straight-line rent adj`.
- Engine: `app/engine/reit.py` with an AFFO-per-share DCF (growth, payout, cap-rate exit) and a P/FFO relative view. The MC variables map onto the same copula machinery.
- Coverage test set: O, PLD, SPG, AMT, EQIX (EQIX and AMT are tower/datacentre REITs with heavy capex, a good stress case).

### 3.4 ADRs and foreign filers (20-F, IFRS) — P3, L
companyfacts for 20-F filers uses the `ifrs-full` taxonomy. Needs: an `ifrs-full` tag map in the normaliser, FX conversion (FRED `DEX*` daily series), and the ADR ratio. No free authoritative feed exists for ADR ratios, so use a manual `adr_ratios.json` override (same pattern as the manual CIK overrides of ADR 010). **OpenFIGI** (free; 25 requests/min without a key) resolves ticker ↔ FIGI ↔ exchange and share class, which also helps with dual classes (GOOGL/GOOG, BRK.A/B). Start with TSM, ASML, NVO, SAP, TM.

### 3.5 Segments — P2, M
companyfacts **excludes dimensional facts**, so segments are not in Mosa's current data. Two free routes:
1. **Financial Statement and Notes data sets** (SEC DERA, quarterly ZIPs). These include dimensional rows (`segments` column), so segment revenue and operating income can be read by `StatementBusinessSegmentsAxis`.
2. Parse the filing's XBRL instance from the archive (heavier; only needed for the latest filing).
ASU 2023-07 (significant segment expenses, effective for FY2024 annual reports) makes segment-level expense data much richer from 2025 filings onward. Product: a segment revenue/margin stack chart, plus an optional **sum-of-the-parts** DCF where each segment gets its own growth and margin path. Engine: run `dcf_core` per segment with a shared WACC and sum the FCFF arrays; this is cheap because the core is already vectorised.

### 3.6 Consensus estimates — P3, S
No good free source exists (this matches the ideas doc). Options, in order of preference:
- **Market-implied** "consensus" = the reverse DCF already computed (free, honest, already in Mosa).
- **Management guidance** from 8-K Ex-99.1 (§2.6), which is free and citable.
- yfinance `revenue_estimate` / `earnings_estimate` behind `MOSA_YF_ESTIMATES=1`, labelled "unofficial, Yahoo, personal use".

### 3.7 Richer macro inputs — P1, S
FRED series to add next to `DGS10`, all public domain: `DGS1`, `DGS5`, `DGS20`, `DGS30` (curve), `T10YIE` (10y breakeven inflation, used as a terminal-growth sanity bound), `BAA10Y` (Baa credit spread, a better default for `cost_of_debt_pretax` than "rf + 1.5%" in `defaults.py`), `USREC` (recession shading on charts), and `CPIAUCSL`. As a fallback when FRED is down, use the **Treasury daily par yield curve XML feed** (`home.treasury.gov`, `data=daily_treasury_yield_curve`). Product: a duration-matched risk-free option (use the 20y yield when `horizon_years=10` with a terminal value), visible in provenance.

### 3.8 Universe snapshot from frames — P1, M
A weekly job pulls about 25 frames (Revenues, OperatingIncomeLoss, NetCashProvidedByOperatingActivities, PaymentsToAcquirePropertyPlantAndEquipment, Assets, StockholdersEquity, ShareBasedCompensation, WeightedAverageNumberOfDilutedSharesOutstanding, ...) for each of the last ~15 fiscal years. That is roughly 400 requests, under a minute at the SEC rate limit. They are stored in `universe(cik, tag, period, value)`. This one table powers base rates (§4.1), sector percentiles (§4.2), better default peers (fixing "AAPL gets MU/AMD/PLTR"), and the screener prerequisite from the ideas doc, without per-company companyfacts fetches.

---

## 4. Analysis

### 4.1 Base-rate badges on assumption sliders — P0, M
**User value:** Every slider gets an outside view: "Revenue growth 12%/yr for 5y: achieved by **6%** of US companies starting at >$100B revenue (2010–2025, n=212)." This is Mauboussin-style base rates, computed from the SEC itself.
**How:** `app/engine/baserates.py` (pure), fed by `universe` (§3.8). Size buckets on starting revenue; output the empirical distribution of 3y/5y revenue CAGR, EBIT-margin change, and capex/revenue. `GET /api/baserates?metric=rev_cagr_5y&rev_bucket=100B+` → `{percentiles, n, period}`. The UI adds a thin percentile strip under `SliderField` (`web/src/components/SliderField.tsx`): where the current value sits in the historical distribution. Data: SEC frames (public domain). Caveat: survivorship and acquisitions inflate growth. Show `n` and a "includes M&A" note.

### 4.2 Quality scores panel — P0, M
New **Quality** tab. Each score shows its components, so it can be audited, never a bare number:
- **Piotroski F-score (0–9):** ROA>0; CFO>0; ΔROA>0; CFO>NI (accruals); Δ(LTdebt/assets)<0; Δcurrent ratio>0; no new shares issued; Δgross margin>0; Δasset turnover>0.
- **Altman Z** (manufacturers) / **Z''** (non-manufacturers, chosen by SIC): Z = 1.2·WC/TA + 1.4·RE/TA + 3.3·EBIT/TA + 0.6·MVE/TL + 1.0·Sales/TA. Zones <1.81 distress, >2.99 safe. Z'' = 6.56·WC/TA + 3.26·RE/TA + 6.72·EBIT/TA + 1.05·BVE/TL.
- **Beneish M-score:** M = −4.84 + 0.92·DSRI + 0.528·GMI + 0.404·AQI + 0.892·SGI + 0.115·DEPI − 0.172·SGAI + 4.679·TATA − 0.327·LVGI; > −1.78 flags likely manipulation (8-variable model).
- **Sloan accruals ratio** (NI − CFO)/avg assets, **cash conversion** CFO/NI, **SBC/FCF**, **net dilution** (Δdiluted shares).
- **Sector percentile** for each score from `universe` (§3.8).
**Data-layer additions** (check against `app/data/normalize.py` once the collaborator's `app/data/` is in git): receivables, current assets/liabilities, gross PP&E, SG&A, retained earnings, total assets/liabilities, long-term debt. All are standard us-gaap tags. **Engine:** `app/engine/quality.py` with golden tests on published textbook examples. **Effort** M (mostly tag mapping).

### 4.3 ROIC tree and capital allocation — P1, M
```
ROIC 28%  (vs WACC 9.1% → economic spread +19 pts, EP $61B)
├─ NOPAT margin 26%      = EBIT margin 31% × (1 − tax 16%)
└─ IC turnover 1.08x     = Revenue / Invested capital
   ├─ NWC / Rev   −8%
   ├─ Net PP&E / Rev  11%
   └─ Goodwill+intang / Rev  4%
Incremental ROIC (5y) = ΔNOPAT / ΔIC = 41%
Reinvestment rate = (capex − D&A + ΔNWC + acquisitions) / NOPAT = 14%
→ implied sustainable growth = ROIIC × reinvestment = 5.7%   ◄ compare with your y1 growth 7%
```
- The **implied sustainable growth** line ties analysis back to the DCF: it is a consistency check between the user's growth and reinvestment assumptions. The engine already forecasts capex and NWC, so `dcf.py` can expose the implied forecast ROIIC per year in `ForecastRow`.
- **Capital allocation ledger (10y):** CFO split into capex, acquisitions, buybacks, dividends, debt paydown. Buybacks are shown **net of SBC dilution**, with the average buyback price vs Mosa's intrinsic value at the time (using point-in-time multiples and price history): "bought back $X at an average 1.3× today's intrinsic value".

### 4.4 Insider and institutional signals — P2, M
- **Form 4** (via `submissions`, form type `4`; the XML per filing, or the SEC's quarterly insider-transaction data sets for history). Signals: **cluster buys** (≥3 distinct insiders with open-market purchases, code `P`, within 30 days); CEO/CFO purchases above $100k; and sales split by the Rule **10b5-1** checkbox (present on Form 4 since April 2023), so planned sales are discounted. Display: markers on `PriceValueChart` and a table.
- **13F** (SEC Form 13F data sets, quarterly): holder count trend, net shares added by all filers, and "new positions among top-50 managers by AUM". The UI must say these lag by up to 45 days after quarter end.
- No score is mixed into the valuation. These are context signals in a **Signals** tab.

### 4.5 8-K event radar and restatement radar — P1, S
- **8-K items** come from `submissions` (item codes are in the JSON). Flag in red: **4.02** (non-reliance on previously issued financials), **4.01** (auditor change), **2.06** (impairment), **5.02** (CEO/CFO departure), **3.01** (delisting notice). Amber: 1.01/2.01 (material agreement/acquisition), 2.03 (new debt).
- **Restatement radar:** companyfacts keeps every filed value for the same tag and period. When a later filing reports a different value for the same `(tag, period)` (beyond a 0.5% tolerance and not a reclassification of a discontinued operation), record a `restatement` event. This costs no extra fetches because the data is already downloaded. It is shown as a data-quality flag and an event marker.

### 4.6 Macro stress scenarios — P1, M
Named templates as data (`app/engine/stress/templates.json`), each a function of company history, applied as an `AssumptionPatch`:

| Template | Revenue | Margin | Rates / risk | Source of magnitudes |
|---|---|---|---|---|
| `gfc_2008` | y1–y2 = company's FY08→FY09 change (sector median from frames if missing) | EBIT margin −(own FY07→FY09 peak-to-trough) for 2y, recover by y4 | ERP +2 pts y0, cost of debt + (BAA10Y 2008 peak − today) | companyfacts, frames, FRED |
| `rates_2022` | none | none | risk-free +2.0 pts, ERP +0.5 | FRED DGS10 2021→2022 |
| `covid_2020` | y1 = own FY19→FY20 change, y2 rebound | own FY20 margin delta | none | companyfacts |
| `stagflation_1974` | real growth −3 pts, nominal +4 | margin −3 pts | rf +3, ERP +1.5 | historical stylised, labelled as such |
| `custom` | user | user | user | none |

Engine: `stress.build(template, fundamentals, macro, a) -> AssumptionPatch` (pure, tested). UI: a **Stress** card on the Monte Carlo tab that shows value and P(value>price) under each template side by side, run through `montecarlo.run` with the stressed centre. An MC run over one stressed centre takes about as long as the existing MC.

### 4.7 Dilution-aware share count — P2, S
Engine debt worth bundling here: project diluted shares as `shares_t = shares_{t-1} × (1 + sbc_dilution − buyback_rate)`, with both rates defaulting from history. Today value per share divides by a constant share count, which overstates value for heavy-SBC names when `sbc_treatment="addback"`. Add `share_count_drift` to `Assumptions` (default 0, LIMITS ±5%/yr).

---

## 5. Decision support

### 5.1 Position sizing from the MC distribution (fractional Kelly) — P1, S
The MC already computes `vals` (10k values per share) inside `montecarlo.run`. Add a pure `app/engine/sizing.py` that runs inside `run()`, so the draws never leave the engine:
- Convert value to return with a **convergence assumption**: by horizon T (default 3y), price moves a fraction `c` (default 0.6) of the gap to value. Per draw: `R_i = (1 + c·(V_i/P − 1))^(1/T)·(1+dy) − 1` (annualised, `dy` = dividend yield).
- Kelly fraction: `f* = argmax_f mean(log(1 + f·R_i − (1−f)·r_f_excess))`, solved numerically on f ∈ [0, 1] (golden-section search; concave, so it converges).
- Report **f\***, **½-Kelly**, and **¼-Kelly**, `P(R<0)`, `P(R<−30%)`, and the expected annualised return. Hard caps: never show more than 25%; show "no position" when f\* ≤ 0.
- `MCResult` gains `sizing: {kelly, half, quarter, exp_return_ann, p_loss, p_loss_30, convergence, horizon}`.
- **Honesty copy** in the UI: Kelly assumes the distribution is right; Mosa's distribution reflects only the user's own input uncertainty; use ¼–½ Kelly.

### 5.2 Expected-return ranking — P1, S (after watchlist)
Watchlist column: expected annualised return from §5.1 plus a **downside-adjusted rank** = `E[R] / CVaR_10%`. Sorting by it answers "where is my next dollar best spent?" across the user's own valuations.

### 5.3 Margin-of-safety policy engine — P1, S
The user writes rules once in Settings; every valuation gets a verdict with reasons.

```yaml
# stored in app/store, edited in a form, evaluated in app/engine/policy.py (pure)
buy_when:
  - price <= mc.p25
  - mc.prob_above_price >= 0.70
  - quality.piotroski >= 6
  - quality.beneish_m < -2.22
  - not events.has("8k_4.02", within_days=365)
trim_when:
  - price >= mc.p75
```
The grammar is a tiny whitelist (`field op number | not events.has(...)`), parsed by Python with no `eval`. Output: `{verdict: "buy"|"hold"|"trim"|"insufficient", passed[], failed[]}`, shown as a badge in `CompanyHeader` with a tooltip listing each rule as passed or failed.

### 5.4 Guidance vs assumptions check — P2, S
Using guidance from §2.6: when the user's y1 revenue growth or margin falls outside management's guided range, show a badge: "Your y1 growth 9% vs guidance 5–6% (8-K 2026-10-30)". This is deterministic once the guidance is extracted.

### 5.5 Pre-commitment ("sell discipline") card — P2, S
When saving a valuation, ask for (a) the price at which the user would add, (b) the facts that would make them sell. The facts are stored as thesis-tracker rows (§2.5, or manual). This feeds alerts and the journal (§6.2).

---

## 6. Workflow

### 6.1 Command palette and keyboard flow — P1, S
`⌘K` / `Ctrl+K`: jump to a ticker, tab, or action ("apply bear", "run MC", "explain", "stress 2008"). Implemented in `web/src/components/CommandPalette.tsx` with no new dependency. This makes Mosa feel like a tool rather than a website, and it complements the keyboard-shortcuts item in the ideas doc.

### 6.2 Decision journal with calibration — P1, M (needs persistence)
Each saved valuation can carry a journal entry: decision (buy/pass/trim), conviction, the MC percentiles at the time, and notes. Beyond the ideas doc's snapshots: a **calibration report** after N entries.
- "Of your valuations older than 2 years, the realised price landed inside your P10–P90 band 58% of the time (expected 80%)." This means your distributions are too narrow, so widen the MC sds. It is computed from stored percentiles plus price history (yfinance, personal use).
- "Your P(value>price) ≥ 70% calls returned +X% vs SPY." This is a Brier-style score on `prob_above_price` against the realised outcome at a chosen horizon.
- No other retail tool tells users whether **their own** uncertainty estimates are calibrated. It also closes the loop on Mosa's tagline ("how wrong you can be").

### 6.3 Earnings-day review mode — P1, M
Triggered when `submissions` shows a new 10-Q/10-K (or 8-K 2.02) for a saved ticker.
```
┌ AAPL — Q4 FY26 review (10-K filed 2026-10-31) ───────────────────────┐
│ Actual vs your assumption path (implied for this period)              │
│  Revenue     $102.5B   vs implied $101.0B   +1.5%  ✓                  │
│  EBIT margin 31.9%     vs path 32.3%        −0.4pt ●                  │
│  Capex/rev   3.1%      vs 3.0%                    ✓                   │
│ Thesis checks: 4 ✓  1 ✗ ("Services >25% of revenue")                  │
│ Events: 8-K 2.02, Form 4: 2 sales (10b5-1)                            │
│ Risk factors: +2 new paragraphs (AI regulation, EU DMA fines)  [diff] │
│ [Roll forward assumptions]  [Keep]  [Explain what changed (AI)]       │
└───────────────────────────────────────────────────────────────────────┘
```
- "Implied for this period": the engine's `ForecastRow` year 1 de-annualised using the seasonality from §3.2. This is a pure function, added to `app/engine/forecast.py`.
- **Roll forward** = rebase the base year to the new TTM, keep the user's fields that were overrides, and re-derive the defaults for the rest. It reuses `derive_assumptions` and the `origin` concept in `store.ts`.

### 6.4 Exports — P1, S–M
- **Excel with live formulas** (M): `app/export/xlsx.py` with `openpyxl` writes an Assumptions sheet (named ranges), a Forecast sheet whose cells are **formulas** (`=Rev_prev*(1+g_t)`, discounting with mid-year factors), and a Bridge sheet. A golden test asserts that a formula evaluation (via the `formulas` package, or LibreOffice headless in CI) matches `value()` to 1e-6. Most tools export values; formulas let the user keep modelling in Excel.
- **PDF one-pager / tear sheet** (S): server-rendered HTML → PDF (WeasyPrint) with value, MoS, scenario bar, MC histogram (ECharts SSR SVG via `echarts.renderToSVGString` in Node, or a matplotlib fallback in Python), quality scores, and top risks.
- **Markdown for Obsidian/Notion** (S): `GET /api/companies/{t}/export.md?assumptions=...` with YAML frontmatter (`ticker, value, mos, p_above, as_of, mosa_link`), tables, and the digest. Notion imports Markdown directly. For Obsidian, an optional `MOSA_OBSIDIAN_VAULT=/path` makes "Save to vault" write `Valuations/AAPL 2026-11-20.md`, which Dataview can then query across valuations.
- **CSV endpoints** for Google Sheets `IMPORTDATA`. This works only if the Mosa instance is reachable from Google (a tunnel), so the docs must say so.

### 6.5 Compare view (2–4 tickers) — P2, M
The ideas doc mentions "two-ticker compare"; this goes further: aligned columns of value, MoS, P(value>price), expected return, Kelly, quality scores and reverse-DCF implied growth, plus **overlaid MC histograms** normalised to price (V/P), so distributions are comparable across tickers.

### 6.6 Shareable links and embeds — P2, S
- Link = `/c/AAPL#v1.<base64url(deflate(JSON{assumptions-as-patch-vs-defaults, data_version, mc_config?}))>` using the browser's native `CompressionStream('deflate-raw')` (no new dependency). Encoding the patch rather than the full assumptions keeps URLs short (~150–400 chars). When the data version differs, the page shows "valued on data from 2026-08; current data differs, show both?"
- **Embed** `/embed/c/AAPL?h=...`: a minimal page with the scenario bar and MC histogram only, for Notion/Obsidian iframes.
- Licence: links carry assumptions, not price series. Viewers' own Mosa instances fetch the data. This keeps Yahoo data out of redistribution. Also requires the SPA deep-link fallback fix (known issue: `StaticFiles html=True` 404s on `/c/AAPL`).

---

## 7. Education and provenance

### 7.1 Guided first valuation — P1, M
A first-run stepper on `/c/:ticker?guide=1`, six steps, each a focused view of existing components:
1. *What does the business earn?* `history` chart and TTM.
2. *How fast will it grow?* growth slider plus base-rate strip (§4.1) plus history CAGR.
3. *How profitable at maturity?* margin target vs 10y range.
4. *How much must it reinvest?* capex/D&A/NWC with the ROIC tree (§4.3) "implied sustainable growth".
5. *What return do you require?* WACC build-up with each component's provenance.
6. *What is it worth, and how wrong can you be?* value, MoS and MC.
Each step has one sentence on "what most people get wrong here" (static copy in `web/src/guide/steps.ts`). No LLM is needed. The optional §2.2 "explain" can be shown at step 6.

### 7.2 Glossary popovers — P1, S
`web/src/glossary.ts`: about 60 terms (FCFF, WACC, ERP, terminal value, mid-year convention, reverse DCF, copula, Spearman, Kelly, Piotroski, ...), each with a 2-line definition, a formula and a "where in Mosa" link. A `<Term k="wacc">` component wraps labels. Typed as a `const` object so `k` is a checked key union.

### 7.3 "Why this number" provenance drill-down — P0, M
Today `default_provenance` is a free-text string per assumption, shown as an `i` tooltip in `SliderField`. Upgrade to a **provenance graph**:
```
Value/share $147.21
└ Equity value $2.19T  = EV $2.24T − net debt $47B
  ├ PV(FCFF 1–10) $0.71T       [forecast table]
  ├ PV(terminal) $1.53T (68%)  = FCFF₁₁ / (WACC 9.1% − g 2.5%) × DF₁₀
  └ Net debt $47B = debt $96B + leases $12B − cash $61B
       └ cash $61B ← us-gaap:CashAndCashEquivalentsAtCarryingValue
                       + MarketableSecuritiesCurrent + long_term_securities (normalizer v7)
                       10-K 0000320193-26-000123, period 2026-09-27, filed 2026-10-31 [EDGAR ↗]
```
- Data layer: keep `accn`, `form`, `filed`, `fy`, `fp` and the chosen tag from companyfacts for each canonical field. These are already in the raw JSON; the normaliser needs to carry them through.
- Engine: `ValuationResult.bridge` gains `nodes: ProvNode[]`, where `ProvNode = {id, label, value, formula?, children: string[], source?: {tag, accession, period, filed, url}}`.
- Endpoint: `GET /api/companies/{t}/provenance` returns data-layer leaves; the engine nodes come with the valuation.
- UI: clicking any number in `ValuationSummary` or `ForecastTable` opens a collapsible tree. Every leaf links to the exact filing on EDGAR.
This is the trust feature. It is also the substrate for §2.2 citations, §6.4 exports, and MCP answers.

### 7.4 "What would change my mind" panel — P2, S
From the existing `breakeven` (reverse solve per variable) in `MCResult`, written as sentences: "Price is justified if growth is ≥ 9.4% for 10y (your 7%), **or** margin target ≥ 38% (yours 34%), **or** WACC ≤ 7.6%." Deterministic templates. This is the most intuitive use of data Mosa already computes.

---

## 8. Integrations

### 8.1 CLI — P1, S
`python -m app.cli` (Typer is optional; `argparse` is enough):
```
mosa value AAPL [--scenario base|bear|bull] [--set revenue_growth_y1=0.05] [--json]
mosa mc AAPL --n 20000 --json
mosa reverse AAPL
mosa stress AAPL gfc_2008
mosa export AAPL --xlsx out.xlsx
mosa refresh AAPL          # fills the documented-but-missing /refresh
```
This calls the service layer directly (no HTTP), so it shares code with the MCP server. It is useful for scripting batch valuations and for tests.

### 8.2 Mosa MCP server — P0, M
**User value:** Any MCP client (MCP-capable agent clients, MCP-capable agent clients, other agents) can ask "is MSFT cheap?" and get Mosa's valuation with a distribution and provenance, not an LLM's guess. Existing open-source EDGAR MCP servers (sec-edgar-mcp, EdgarTools, Equibles) return **data**; Mosa returns a **valuation**.
**How:** `app/mcp/server.py` with the official Python MCP SDK (FastMCP). Two transports: **stdio** (`python -m app.mcp`) for desktop clients, and **streamable HTTP** mounted at `/mcp` on the FastAPI app, bound to localhost by default.

| Tool | Input | Output (summarised JSON) |
|---|---|---|
| `search_ticker` | `q` | `[{ticker, name, cik}]` |
| `get_company` | `ticker` | meta, price, history, data-quality flags, default scenarios |
| `value_stock` | `ticker, scenario?, patch?` | value/share, MoS, bridge, scenario values, warnings |
| `reverse_dcf` | `ticker, solve_for?` | implied growth/margin/WACC |
| `monte_carlo` | `ticker, n?, patch?` | percentiles, P(value>price), tornado top 5, sizing |
| `relative_value` | `ticker` | multiples vs peers/history, blended value |
| `quality_scores` | `ticker` | Piotroski/Altman/Beneish with components |
| `stress_test` | `ticker, template` | value and P(>price) under the template |
| `explain_number` | `ticker, node_id` | provenance subtree with filing links |
| `compare` | `tickers[]` | §6.5 table |

Resources: `mosa://company/{ticker}` and `mosa://valuation/{id}` (saved). Prompts: `value-a-stock`, `pre-mortem`.
Design: tools return **compact** JSON (no 262-point price series) to save agent context. Every numeric output includes `as_of` and `data_version`. Tools are read-only except `save_valuation`, which needs a `--allow-write` flag.
**Effort:** M (most of the work is a service-layer refactor so the routes, CLI and MCP share code). **Licence note:** the MCP server returns Yahoo prices to the local user's own agent, which is personal use. Do not expose `/mcp` publicly.

### 8.3 Broker CSV import → holdings — P2, M (needs portfolio from the ideas doc)
`app/importers/{schwab,fidelity,ibkr_flex,vanguard,generic}.py`, each `parse(bytes) -> list[Holding]` with Pydantic validation and a detection function (header fingerprint). A generic mapper UI handles unknown CSVs (pick column → field). Holdings get cost basis, so the portfolio view can show "unrealised gain vs intrinsic value" and the **Kelly vs actual weight** gap (§5.1): "AAPL is 18% of your book; ½-Kelly from your own MC says 6%."

### 8.4 Notifications — P3, S
Builds on the ideas doc's alerts: delivery via **ntfy.sh** (self-hostable, HTTP POST), email (SMTP), or desktop. The alert sources are the new events (§4.5 8-K red flags, §6.3 new filing) as well as price-vs-value thresholds.

### 8.5 Read-only JSON API docs and SDK types — P2, S
Generate `web/src/api/types.ts` from the FastAPI OpenAPI schema (`openapi-typescript`) so the backend and frontend types cannot drift. This removes hand-maintained duplication and fits the "no `any`" rule.

---

## 9. Top 15 bets

Ranked by value ÷ effort (S=1, M=2.5, L=6). "Value" (1–5) reflects how much the feature advances the tagline ("what it's worth, how wrong you can be") and how much it differentiates Mosa.

| # | Feature | § | Value | Effort | Ratio | Depends on | Priority |
|---|---|---|---|---|---|---|---|
| 1 | "What would change my mind" sentences from breakevens | 7.4 | 4 | S | 4.0 | none | P1 |
| 2 | `AssumptionPatch` primitive + `/patch` endpoint | 1.1 | 4 | S | 4.0 | none | P0 |
| 3 | 8-K red-flag events + restatement radar | 4.5 | 4 | S | 4.0 | 1.3 | P1 |
| 4 | Fractional Kelly + expected annual return from MC | 5.1 | 4 | S | 4.0 | none | P1 |
| 5 | Natural-language scenarios (small model, patch-based) | 2.4 | 4 | S | 4.0 | 1.1, 2.0, 4.6 | P1 |
| 6 | Margin-of-safety policy engine | 5.3 | 3 | S | 3.0 | 4.2 for quality rules | P1 |
| 7 | CLI (`python -m app.cli`) | 8.1 | 3 | S | 3.0 | service refactor | P1 |
| 8 | Mosa MCP server | 8.2 | 5 | M | 2.0 | 8.1 | P0 |
| 9 | Provenance drill-down to filing accession | 7.3 | 5 | M | 2.0 | data layer carries `accn` | P0 |
| 10 | Base-rate badges from SEC frames | 4.1 | 5 | M | 2.0 | 3.8 | P0 |
| 11 | Quality scores (Piotroski, Altman, Beneish, accruals) | 4.2 | 4 | M | 1.6 | tag additions | P0 |
| 12 | Macro stress templates (2008, 2022, 2020) | 4.6 | 4 | M | 1.6 | 1.1, 3.7 | P1 |
| 13 | Financials tab (annual/quarterly/TTM, provenance cells) | 3.1 | 4 | M | 1.6 | none | P0 |
| 14 | Assumption challenger (rule lint + frontier model) | 2.3 | 4 | M | 1.6 | 2.0, 4.1 | P1 |
| 15 | Excel export with live formulas | 6.4 | 4 | M | 1.6 | none | P1 |

Just outside the top 15: decision journal with calibration (§6.2; value 5, but needs persistence first), filing digest (§2.1), earnings-day review (§6.3), ROIC tree (§4.3).

---

## 10. Phasing

| Phase | Theme | Items | Gate |
|---|---|---|---|
| **A** (3–5 wks) | Deterministic depth, no LLM, no persistence | 1.1, 1.3, 7.4, 5.1, 4.5, 3.7, 3.1, 4.2, 7.3, 8.1, 8.2 | `app/data/` restored in git (known blocker); golden tests for each engine module |
| **B** (3–4 wks) | Universe and outside view | 3.8, 4.1, 4.6, 4.3, 5.3, 7.1, 7.2 | frames job runs under SEC rate limits (<1 min/week) |
| **C** (4–6 wks) | Persistence and workflow | 1.2, 6.2, 6.3, 6.4, 6.6, 5.2, 5.5, 8.4 | single-user vs shared decision (ideas doc) |
| **D** (3–4 wks) | LLM layer (flagged) | 2.0, 2.4, 2.2, 2.3, 2.1, 2.6, 2.5, 2.7, 2.8 | budget guard + numeric-claim guard tested; eval set of 30 companies for the challenger |
| **E** (multi-wk) | Coverage | 3.3 REIT, 3.5 segments, 3.4 ADR, 4.4 insiders/13F, 8.3 broker import | per-sector golden tickers |

Phase A deliberately comes before the LLM work: base rates, provenance and quality scores are the **facts** the LLM features need in order to be useful rather than merely fluent.

---

## Appendix A: data sources and licences

| Source | Endpoint | Use in Mosa | Licence / terms | Limits |
|---|---|---|---|---|
| SEC companyfacts | `data.sec.gov/api/xbrl/companyfacts/CIK##########.json` | already used; add `accn`/`filed` carry-through, restatements | US gov, public domain | 10 req/s, User-Agent with contact required |
| SEC frames | `data.sec.gov/api/xbrl/frames/{tax}/{tag}/{unit}/{CY####[Q#][I]}.json` | universe, base rates, percentiles, peers | public domain | same; one fact per filer per period |
| SEC submissions | `data.sec.gov/submissions/CIK##########.json` | filings list, 8-K items, Form 4 list, new-filing trigger | public domain | same |
| EDGAR full-text search | `efts.sec.gov/LATEST/search-index?q=...&forms=...` | "find mentions of 'going concern' / 'material weakness'" across filings | public domain | unofficial JSON; 10k hits per query cap |
| EDGAR Archives | `sec.gov/Archives/edgar/data/{cik}/{acc}/...` | 10-K/10-Q/8-K text for digests | public domain | same |
| Financial Statement & Notes data sets | `sec.gov/data-research/...` quarterly ZIP | segments (dimensional), notes | public domain | large ZIPs; quarterly lag |
| Form 13F data sets | sec.gov quarterly ZIP | institutional holdings | public domain | ~45-day reporting lag |
| Insider transactions (Form 3/4/5) | per-filing XML via submissions; SEC quarterly insider data sets (verify current URL) | cluster buys, 10b5-1 flag | public domain | same |
| FRED | `api.stlouisfed.org/fred/series/observations` | DGS*, T10YIE, BAA10Y, USREC, DEX* | most series public domain; some third-party series (e.g. ICE BofA indices) are copyrighted, so avoid those | free API key |
| Treasury par yield curve | `home.treasury.gov/...xml?data=daily_treasury_yield_curve` | risk-free fallback, curve | public domain | XML; browser access removed, API access remains |
| OpenFIGI | `api.openfigi.com/v3/mapping` | ticker↔FIGI, share class, ADR resolution | free (Bloomberg, open licence) | ~25 req/min without key; higher with free key |
| yfinance | Yahoo unofficial | prices, sector, (optional) estimates | Yahoo terms: personal use; do not redistribute | unofficial, can break |
| Damodaran | pages.stern.nyu.edu | ERP, industry betas/multiples | free with attribution | manual refresh |
| Transcripts | FMP / Benzinga / ROIC.ai (paid or limited free) | optional §2.6 adapter | commercial | key required |

## Appendix B: LLM cost model

Prices: small model $0.10/$0.50, mid-tier model $2/$10, frontier model $4/$20 per 1M input/output tokens. Cache reads: mid-tier model $0.10, frontier model $0.20. Batch: −50%.

| Feature | Model | Input tok | Output tok | Cost / call | Typical monthly (1 active user, 20 tickers) |
|---|---|---|---|---|---|
| NL scenario → patch | small model | 3k | 0.3k | $0.0005 | <$0.05 |
| Risk-factor diff triage | small model | 5k | 0.5k | $0.001 | <$0.05 |
| Explain valuation | mid-tier model | 8k | 0.8k | $0.024 | ~$1 |
| 10-K digest (Items 1/1A/7) | mid-tier model | 75k | 3k | $0.18 (batch $0.09) | ~$1 (cached per accession; 10-Qs ~1/3 of that) |
| 8-K Ex-99.1 digest | mid-tier model | 10k | 1.5k | $0.035 | ~$0.70 |
| Assumption challenger | frontier model | 30k | 2.5k | $0.17 | ~$3 |
| Thesis extraction | frontier model | 35k | 3k | $0.20 | ~$1 |
| Ask Mosa (tool loop, ~4 turns) | frontier model | 40k (mostly cached) | 3k | $0.10–0.30 | ~$3 |
| Nightly digest (batch) | mid-tier model | 6k × 20 | 0.6k × 20 | $0.18/night | ~$5 |
| **Total** | | | | | **~$10–15** → default cap `MOSA_LLM_BUDGET_USD=10` with per-feature toggles |
