# 02 — Market intelligence: where Mosa fits, and how it wins

> **Tracking issue:** [#200](https://github.com/yalicohen12/Mosa/issues/200) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

> Status: planning input (November 2026). Prices were checked by web research in November 2026. Most come from third-party reviews because vendor pricing pages block automated fetches. Each claim has a confidence label. Re-verify before quoting any price publicly.

## TL;DR
1. The paid "fair value" market is crowded and cheap: Alpha Spread at $144–240/yr, Simply Wall St at about $131–258/yr, Morningstar at $249/yr, Seeking Alpha Premium at $299/yr. None of them shows a **probability distribution of intrinsic value** for any ticker. Morningstar's qualitative Uncertainty Rating is the closest thing. Monte Carlo margin of safety is real white space, but it is a feature, not a moat.
2. The defensible position is **open, reproducible valuation**: open-source engine, self-hosted, every formula visible, and assumptions exportable as a file. No commercial competitor can copy that without giving up its business model. Today it is undermined by one fact: **the repo has no LICENSE file, so Mosa is not legally open source.**
3. Data licensing decides the business model. SEC EDGAR is public and redistributable (with credit). FRED DGS10 is "Public Domain: Citation Requested". **Yahoo's API terms forbid deriving income or sublicensing**, and yfinance is an unofficial wrapper. So **a hosted or paid Mosa cannot ship on yfinance.** Self-hosted, where each user fetches their own data, is the clean model. A hosted tier needs a licensed end-of-day price feed behind a provider interface.
4. Best initial segments: (a) DIY fundamental and value investors who already build DCF spreadsheets, (b) finance students and CFA candidates (about 90–100k Level I sittings a year, and simulation is in the curriculum), (c) investing newsletter writers who need defensible, shareable valuation visuals. Small RIAs come later: they need compliance, auth and licensed data.
5. Go-to-market is distribution-led, not sales-led: Docker on r/selfhosted, Show HN, r/ValueInvesting / r/SecurityAnalysis, a fixtures-only public demo, a `mosa-engine` PyPI package for notebooks, and a shareable "valuation card" export with attribution as the viral loop. The main threats are AI copilots (Fiscal.ai, general LLMs) doing "good enough" DCFs, and incumbents adding a Monte Carlo tab.

---

## 1. Landscape

### 1.1 Competitor table

| Competitor | Type | Price (USD, 2026) | Their edge | Their weakness vs Mosa | Confidence |
|---|---|---|---|---|---|
| **Alpha Spread** | Direct | Free (3 reports/wk); Premium $144/yr; Unlimited $240/yr; Enterprise from $150/mo [1] | Mosa's stated inspiration. Polished DCF and relative valuation for global stocks, bear/base/bull, editable DCF, a headline value that blends DCF and relative, AI prompts | No Monte Carlo found. Users report weak assumption visibility [1]. Relative weights are not customisable [1]. Closed source, report quotas | High (price), Med (features) |
| **Simply Wall St** | Direct | Premium about $131/yr; Unlimited about $258/yr [2] | Snowflake visual, huge retail brand, global coverage, publishes its DCF method on GitHub (`simplywallst/company-analysis-model`) [3], user "Narratives" | Single-number fair value. A 2-stage model with generic defaults. No user-defined distributions | Med |
| **GuruFocus** | Direct | Premium $499/yr; PremiumPlus $1,348/yr; Professional $2,398/yr (official page) [4] | DCF and reverse-DCF calculators, GF Value, guru 13F tracking, deep value-investor history | Expensive, cluttered UI, deterministic calculators only | High (price) |
| **Morningstar Investor** | Direct (analyst-led) | $249/yr or $34.95/mo; $25/yr for students [5] | Analyst Fair Value Estimate plus an **Uncertainty Rating** (Low to Extreme) that widens the star bands, so margin of safety depends on uncertainty [6] | Uncertainty is a qualitative bucket, not a computed distribution. You cannot change the analyst's assumptions. Coverage is about 1,500 stocks with analyst coverage (my belief, unverified) | High |
| **Seeking Alpha Premium** | Indirect | $299/yr list; Alpha Picks $499/yr; Pro $2,400/yr [7] | Quant ratings (valuation, growth, profitability, momentum, revisions), crowd articles | No DCF engine. "Valuation" is a factor grade relative to sector | High |
| **TIKR** | Indirect | Plus $24.95/mo; Pro $54.95/mo; Ultimate tier [8] | Institutional-grade (S&P Capital IQ) fundamentals and estimates, Guided Valuation Model (consensus-driven) | The valuation model is a multiple times consensus EPS, not a cash-flow DCF. No probabilities | Med–High |
| **Koyfin** | Indirect | Plus about $39/mo; Premium about $79/mo; Advisor tiers $209–299/mo. Pro retired April 2026 [9] | Best-in-class charting and dashboards, increasingly aimed at RIAs | No native DCF or Monte Carlo (I believe; not re-verified) | Med |
| **Stock Rover** | Indirect | Essentials $79.99/yr; Premium $179.99/yr; Premium Plus $279.99/yr [10] | Screener with 700+ metrics, its own Fair Value and Margin of Safety metric, portfolio analytics | Fair value is a vendor black box. US/Canada only | High (price) |
| **Fiscal.ai (ex-FinChat)** | Indirect / AI threat | Free; Pro about $49/mo; Max about $99/mo [11] | LLM copilot over licensed data, KPI and segment data, audit links to filings | Conversational answers can be made to sound plausible for any number. No rigorous uncertainty model | Med |
| **valueinvesting.io** | Direct | Paid, 7-day trial, quarterly or annual (prices not retrieved) [12] | Editable DCF and WACC for 45k global stocks, full assumption visibility | Deterministic. Closed | Low–Med |
| **discountingcashflows.com** | Direct | Freemium (not priced here) [13] | Many model templates (including two-stage excess return for financials), editable | Deterministic. Closed engine | Low–Med |
| **Stockopedia** | Indirect | UK £295/yr; Global £975/yr; US "on request" [14] | StockRanks factor scores (quality, value, momentum), strong UK base | Factor model, not intrinsic value. US is secondary | Med |
| **Macrotrends** | Indirect (data) | Free with a paid Pro tier [15] | Long free fundamental history charts | Terms **forbid using the service to build competing products or datasets** [15], so it is not a data source for Mosa | High (terms) |
| **Finbox.io** | Direct (historic) | Not confirmed | Was a well-known fair-value and DCF-template site | 2026 status not confirmed. Search results conflate it with FinBox (Indian lending) | Low |
| **OpenBB** | Open-source / enterprise | ODP v5 Apache-2.0. Workspace free for individuals, seats about $500/yr for Snowflake-hosted, custom for self-hosted [16] | Open data platform with many providers, a big community, an AI workspace | A data and terminal platform, not an opinionated valuation engine. No margin-of-safety workflow | Med |
| **Bloomberg / CapIQ / FactSet** | Enterprise | $10k–30k+/seat (common knowledge, not re-verified) | Data, Excel add-ins | Out of the DIY budget. Valuation is done in Excel anyway | Med |
| **Excel or Google Sheets DCF template** | **Status quo** | Free | Total control, familiar, works with any data | Manual data entry, no Monte Carlo without @RISK or Crystal Ball (costly add-ins), error-prone, not shareable as an interactive model | High |
| **Python notebooks (yfinance + numpy)** | Status quo (technical users) | Free | Infinite flexibility. Monte Carlo DCF tutorials are common (TDS, Substack) [17] | Each person rebuilds the pipeline. No UI, no data cleaning, no XBRL normalisation | High |
| **"Do nothing": buy the index / trust the Morningstar star** | Status quo | $0 | Zero effort | No conviction, no learning | High |

### 1.2 Feature comparison matrix

Legend: ✅ yes · ◐ partial · ❌ no · ? not verified

| Capability | **Mosa (today)** | Alpha Spread | Simply Wall St | GuruFocus | Morningstar | TIKR | Stock Rover | Seeking Alpha | Fiscal.ai | valueinvesting.io | Sheets / notebook |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Cash-flow DCF on any covered ticker | ✅ FCFF | ✅ | ✅ 2-stage | ✅ | ◐ analyst-only | ❌ (multiple × EPS) | ◐ black box | ❌ | ◐ via AI | ✅ | ✅ manual |
| User-editable assumptions | ✅ live sliders | ✅ | ◐ Narratives | ✅ | ❌ | ✅ | ❌ | ❌ | ◐ | ✅ | ✅ |
| Per-year growth path | ✅ | ? | ❌ | ❌ | n/a | ✅ | ❌ | ❌ | ? | ? | ✅ |
| Bear / base / bull scenarios | ✅ weighted 25/50/25 | ✅ | ❌ | ❌ | ◐ bull/bear text | ◐ low/mid/high | ❌ | ❌ | ❌ | ? | manual |
| Reverse DCF (implied growth) | ✅ | ? | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | ◐ | ? | manual |
| WACC × g sensitivity grid | ✅ | ✅ | ❌ | ◐ | ❌ | ❌ | ❌ | ❌ | ❌ | ? | manual |
| **Monte Carlo value distribution** | ✅ 10k draws, copula | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ◐ add-in or code |
| **P(value > price)** | ✅ | ❌ | ❌ | ❌ | ◐ qualitative uncertainty | ❌ | ❌ | ❌ | ❌ | ❌ | ◐ |
| Tornado / driver attribution | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ◐ |
| Relative valuation vs peers and own history | ✅ 7 TTM multiples | ✅ | ✅ | ✅ | ◐ | ✅ | ✅ | ✅ grades | ✅ | ✅ | manual |
| Financials (banks, insurers) | ❌ (phase 5 spec) | ✅ | ✅ excess returns | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ? | manual |
| Global coverage | ❌ US large/mid | ✅ | ✅ | ✅ | ✅ | ✅ | ◐ US/CA | ◐ | ✅ | ✅ | any |
| Consensus estimates | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ? | paid |
| Screener / watchlist | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| Formula transparency | ✅ code plus `docs/models/` | ◐ | ◐ GitHub docs | ◐ | ◐ methodology PDF | ◐ | ❌ | ❌ | ❌ | ✅ | ✅ |
| Reproducible / exportable assumptions | ❌ (no persistence yet) | ❌ | ❌ | ❌ | ❌ | ◐ saved models | ❌ | ❌ | ◐ export | ? | ✅ file |
| Self-hosted / private | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| Open source | ❌ **(no LICENSE)** | ❌ | ◐ docs only | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | n/a |
| Price | Free | $0–240/yr | $0–258/yr | $499+/yr | $249/yr | $0–660/yr | $80–280/yr | $299/yr | $0–1,188/yr | paid | free |

Takeaways:
- Mosa's analytical depth on **one ticker** already beats every retail tool in the uncertainty rows. That is the only part of the table where Mosa leads.
- Mosa loses on **breadth**: no screener, no financials, no global coverage, no estimates, no persistence. Do not compete there. The strategy is to own "the second step": you found an idea elsewhere, and Mosa tells you how wrong you can be.

---

## 2. Target segments

| Segment | Size signal (sourced) | Job to be done | Fit today | Willingness to pay | Priority |
|---|---|---|---|---|---|
| **DIY fundamental and value investors** (spreadsheet DCF builders) | 33% of US investors had self-directed accounts in 2025, up from 19% in 2018 (Broadridge) [18]. Schwab alone has 38.5M active brokerage accounts [18]. Only a small fraction build DCFs (assumption: 1–3%) | "Sanity-check my thesis and size my margin of safety before I buy" | High: US large/mid caps are exactly what they hold | Proven at $130–300/yr (Alpha Spread, Simply Wall St, Morningstar) | **P0** |
| **Finance students and CFA candidates** | CFA Level I: 24,227 sat in May 2025, 26,000+ in August 2025, about 19,800 in February 2025 [19]. More than 31,000 sat in May 2026 [19]. About 90–100k Level I sittings a year | Learn DCF and simulation hands-on. Monte Carlo simulation is in CFA quantitative methods | High: transparent formulas are a teaching asset | Low (Morningstar charges students $25/yr [5]). Value comes from reach and word of mouth | **P1** |
| **Investing newsletter writers** (Substack and similar) | Trackers list 525–786 ranked finance newsletters on Substack's public leaderboards [20]. Top ones have 10k+ paid subscribers | Publish defensible, reproducible valuations with attractive charts | Medium: needs an export or share feature | Medium. Their output is distribution for Mosa (every chart carries attribution) | **P1** |
| **Self-hosters and privacy-minded quants** | r/selfhosted and HN audiences (no reliable size figure) | Run their own stack. No data leaves the machine | High: Mosa is already self-hosted | Low, but they are the earliest adopters and contributors | **P1** (launch audience) |
| **Small RIAs** | Koyfin's Advisor tiers at $209–299/mo show the budget [9] | Client-ready valuation notes, compliance archive | Low: needs auth, licensed data, audit trail, PDF | High, but a different product | **P3** (later) |

### Market size (order-of-magnitude, explicit assumptions)

Analyst reports put "investment research platforms" at about $6.5B (2025, TBRC) to $9.2B (Marketintelo) worldwide, and a narrower "screeners and research tools" segment at about $2.1B [21]. These top-down figures mostly reflect institutional spending and are not useful for sizing Mosa.

Bottom-up for the US retail valuation-tool niche:

```
US investors with self-directed accounts      ~ 30–40M (Broadridge 33% share × ~100M+ investing adults; assumption)
× share who do intrinsic-value work           ~ 3–5%      → 1–2M people
× share who pay for a valuation tool          ~ 20–30%    → 200–600k paying
× ARPU                                        ~ $150–250/yr
= US paid valuation-tool SAM                  ≈ $30M–150M/yr
```
Cross-check: Simply Wall St and Alpha Spread are venture-scale businesses at these price points with global user bases, so a low-hundreds-of-millions global figure is plausible. Confidence: low–medium. These are assumptions, not data.

**For Mosa specifically,** a self-hosted open-source tool does not capture this revenue. The realistic near-term "obtainable market" is **attention**: 1–5k GitHub stars, a few hundred weekly self-hosters, and 10–50 newsletter authors using exports within 12 months. Revenue options (section 6) only open once the data-licensing question is solved.

---

## 3. Market gaps and opportunities

1. **No retail tool answers "how wrong can I be?" quantitatively.** Every competitor gives a point estimate, or at most bear/base/bull. Morningstar's Uncertainty Rating is the only mainstream product that ties margin of safety to uncertainty, and it is a 5-level analyst label [6]. This underserves disciplined value investors. It stays open because a computed distribution exposes how fragile the point estimate is, which is bad for the conversion copy of sites that sell "X% undervalued".
2. **Valuations are not reproducible.** You cannot hand someone an Alpha Spread valuation with your edited assumptions and have them get the same number next month. This underserves newsletter writers and teachers. It stays open because closed SaaS products have no incentive to make models portable.
3. **Black-box defaults.** Users complain about assumption visibility even at Alpha Spread [1]. Stock Rover's fair value is opaque. Mosa's `docs/models/*.md` and single engine (`app/engine/dcf.py`) are a structural answer, but the UI does not surface them yet.
4. **The spreadsheet-to-simulation jump is expensive.** @RISK-style add-ins cost hundreds of dollars a year. Notebooks need coding. Students and DIY investors have no free, visual Monte Carlo DCF.
5. **Privacy.** Every SaaS tool sees your watchlist and theses. Some self-hosters care about this. OpenBB serves privacy plus data, but no one serves privacy plus valuation.
6. **AI copilots produce numbers without error bars.** Fiscal.ai and general LLMs will happily produce a DCF. A **tool-callable engine that returns a distribution** (an MCP server or API) is a gap: it turns Mosa into the "calculator" those agents call, rather than a competitor to them.

---

## 4. Our defensible advantages (and how long each lasts)

| Advantage | Moat or feature? | Time to erode | Notes |
|---|---|---|---|
| Monte Carlo with Gaussian copula, P(value>price), tornado, breakevens (`app/engine/montecarlo.py`, `web/src/components/MonteCarlo.tsx`) | **Feature.** Alpha Spread or Simply Wall St could ship a basic version in a quarter | 6–12 months after anyone decides to copy it | Lead with it in marketing, but do not rely on it alone |
| Open source with transparent, documented formulas | **Structural moat against SaaS.** Closed competitors cannot open their models without commoditising themselves | Durable, *if* a LICENSE is added | Blocked today: no LICENSE file in the repo |
| Self-hosted on free public data (EDGAR XBRL normalisation in the data layer) | Moderate. The XBRL normalisation and D&A, lease and share-count fixes are accumulated know-how | 12–24 months for a newcomer | Data quality issues (partial D&A on MSFT/AVGO/ORCL/AMD, stale XOM CIK) erode trust and must be fixed first |
| Portable "valuation as a file" (assumptions JSON plus data version) | **Potential moat through ecosystem and switching costs** once newsletters and classes publish `.mosa.json` files | Durable if adopted | Not built. Needs persistence (ideas doc) plus an export format |
| Community-curated peer sets and defaults (`peers.json`) | Potential network effect | Slow to build | Today's default peers are loose (AAPL gets MU/AMD/PLTR) |

Honest view: Mosa has **no data moat, no network effect today, and no distribution.** The only lasting edge is to be the open, auditable reference implementation of margin-of-safety valuation. Everything in sections 5–7 serves that.

---

## 5. Positioning recommendation

> **For** self-directed value investors and finance learners **who** want to know not just what a stock is worth but how wrong they can be before losing money, **Mosa** is an **open-source, self-hosted valuation workbench** **that** turns a DCF into a probability of margin of safety you can inspect, change and share, **unlike** Alpha Spread, Simply Wall St or a spreadsheet template, **because** every formula is open, every assumption is portable, and the uncertainty is computed rather than asserted.

Short form for README and landing page: **"Valuation with error bars. Open source, runs on your machine."**

Messaging pillars, with the proof point for each:
1. *A distribution, not a number*: histogram, P(value>price), and the price's percentile (MC tab).
2. *Every number is traceable*: a methodology page that links each output to its formula in `docs/models/`.
3. *Your data stays yours*: self-hosted, no account, no telemetry.
4. *Share the model, not a screenshot*: valuation file plus card export (to build).

Things to avoid saying: "X% undervalued" as a headline. That copies competitors and contradicts the thesis. Say "P(value > price) = 72%, price sits at the 28th percentile."

---

## 6. Data licensing: can Mosa be hosted?

| Source | Used for (in Mosa) | Terms (what I found) | Self-hosted, personal | Hosted, free public | Hosted, paid |
|---|---|---|---|---|---|
| **SEC EDGAR** companyfacts | Fundamentals, shares, filing dates | "Information presented on sec.gov is considered public information and may be copied or further distributed by users" (credit the SEC) [22]. Fair access: max 10 req/s, declared User-Agent [23] | ✅ | ✅ (server-side cache, rate limiter, attribution) | ✅ |
| **FRED DGS10** | Risk-free rate | Series tag "Public Domain: Citation Requested", source Fed Board H.15 [24]. FRED forbids commercial redistribution only for *copyrighted* third-party series [25] | ✅ | ✅ with citation | ✅ with citation. Can also source directly from Treasury or Fed H.15 to remove the dependency on FRED terms |
| **Yahoo via yfinance** (`requirements.txt`) | Prices, price history (beta vs SPY, point-in-time multiples, per `docs/architecture/data-layer.md`) | Yahoo API terms: licence is "non-sublicenseable, revocable". You may not "derive income from the use or provision of the Yahoo APIs" or use them "in a product or service that competes with" Yahoo [26]. yfinance itself says it is unofficial and meant for personal or research use [27] | ◐ Defensible: each user fetches for their own personal use. yfinance can break or be blocked at any time | ❌ Serving Yahoo data to third parties is redistribution | ❌ Explicitly prohibited |
| **Damodaran CSVs** (optional) | ERP, industry betas and multiples | Free on NYU pages. I found no explicit licence (not verified) | ✅ user downloads | ◐ Cite and link. Do not bundle raw files without permission | ◐ Ask permission |
| **Macrotrends** | Not used | Terms forbid using it to build competing tools or datasets [15] | Do not use | Do not use | Do not use |

**Conclusion:** the current architecture is legally clean **only as self-hosted personal software where each installation fetches its own data.** Before any hosted demo with live data, or any paid tier:
- Put prices behind a `PriceProvider` interface (yfinance stays as the default for self-hosting). Add a licensed end-of-day provider (for example Tiingo, EODHD commercial or Massive/Polygon; prices to be verified) plus a **manual price override**. Commercial display and redistribution licences differ, and free tiers are usually personal-only [28].
- Make the public demo **fixtures-only** (`VITE_USE_FIXTURES=1`, `web/src/fixtures/`), with a small, dated, attributed snapshot. This avoids live redistribution. It still contains a few Yahoo-derived prices, a low risk at that scale, but label it.
- Add an attribution footer ("Fundamentals: SEC EDGAR. Rates: Board of Governors of the Federal Reserve System via FRED. Prices: Yahoo Finance, personal use") and an **educational-use / not-investment-advice disclaimer**. Impersonal, general publications are generally outside the US Advisers Act ("publisher's exclusion"). That is my understanding, not legal advice, so get counsel before charging money.

**Licence decision for Mosa's own code (blocking).** With no LICENSE file, default copyright applies, so nobody may legally fork, self-host-and-modify, or contribute safely. Options:
- **AGPL-3.0** for the app: hosted forks must publish their changes, which protects against a SaaS clone. OpenBB went MIT → AGPL in 2024, then Apache-2.0 for ODP v5 [16]. That shows AGPL can deter adoption by libraries and businesses.
- **Apache-2.0 / MIT** for a separately published `mosa-engine` (pure `app/engine/*`): maximises use in notebooks, classes and LLM tools.
- Recommendation: **AGPL-3.0 for the app, Apache-2.0 for the engine package.** Both collaborators must agree in writing, because both hold copyright. Record it as a new ADR (number assigned in 00-master-plan.md) in `docs/architecture/decisions.md`.

---

## 7. Distribution channels

| Channel | Audience | Asset needed | Effort | Expected effect |
|---|---|---|---|---|
| GitHub README rewrite plus 30-second GIF of the MC tab | All | Positioning copy, comparison table (trimmed version of section 1.2) | S | Converts every other channel |
| r/selfhosted, Awesome-Selfhosted list, Umbrel/CasaOS/Unraid app catalogs | Self-hosters | Docker image on GHCR, `docker-compose.yml`, healthcheck (`/api/health` exists) | M | Steady installs, first contributors |
| Show HN, r/ValueInvesting, r/SecurityAnalysis, r/investing | DIY investors | Fixtures-only live demo (no install), launch post: "Valuation with error bars" | S | Spike of stars and feedback. HN favours open-source, self-hosted tools |
| PyPI `mosa-engine` plus 3 Jupyter notebooks | Students, quants | Engine packaged with no FastAPI dependency | M | Classroom and course adoption |
| Finance professors, university investment clubs, CFA study communities (r/CFA, AnalystForum) | Students | "Monte Carlo DCF lab" assignment pack | M | Low cost, high credibility |
| Newsletter authors (direct outreach to 20 Substack value writers) | Writers and their readers | Valuation card PNG/SVG export with "Made with Mosa" footer, plus reproducible `.mosa.json` | M | Viral loop: each post exposes thousands of readers |
| MCP server / tool API over the engine | LLM-agent users (general-purpose AI assistants, Fiscal.ai-style workflows) | `POST /api/montecarlo` wrapped as MCP tools | M | Positions Mosa as the calculator agents call, not a competitor to them |
| YouTube finance-education creators | DIY investors | Demo script, sample valuations | S | Medium reach, slow |

---

## 8. Threats

| Threat | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Yahoo blocks or changes endpoints, so yfinance breaks (this has happened repeatedly) | High | High: no prices means no margin of safety | `PriceProvider` abstraction, manual price override, cache last good price with a staleness badge |
| Data licensing blocks any hosted or paid model | Certain if nothing changes | High for monetisation | Section 6 plan. Decide self-hosted-only vs hosted (ADR) |
| Incumbent ships a Monte Carlo tab (Alpha Spread is the most likely) | Medium (12–24 months) | Medium | Compete on openness and portability, not on MC alone |
| AI copilots make a "good enough" DCF free and conversational | High | Medium–High | Be the verifiable tool behind them (MCP). Lead with calibration evidence |
| False precision: users read P(value>price)=80% as an 80% chance of profit | High | High (reputation) | UI caveats already specified in `docs/models/monte-carlo.md`. Add a **calibration backtest** and publish the results |
| EDGAR XBRL quality (partial D&A, stale CIKs) produces visibly wrong values on mega caps | High (already observed) | High: the first impression on HN will check AAPL, MSFT, NVDA | Fix data issues before launch. Add a data-quality badge per ticker |
| Maintainer bandwidth (2 people, 6 commits) | High | High | Keep scope narrow (section 1.2 takeaway). Use good-first-issue labels after licensing |
| Regulatory: perceived as investment advice | Low (impersonal tool) | Medium | Disclaimer, no buy/sell language, no personalised recommendations |

---

## 9. Prioritised actions and phasing

| # | Action | Priority | Effort | Phase |
|---|---|---|---|---|
| 1 | Add LICENSE (AGPL app, Apache engine) plus licence ADR | P0 | S | 0 |
| 2 | Data-source licensing doc plus UI attribution footer and disclaimer | P0 | S | 0 |
| 3 | Fix launch-blocking data quality on the top 30 tickers (see brief) and add a per-ticker data-quality badge | P0 | M | 0 |
| 4 | `PriceProvider` abstraction plus manual price override | P1 | M | 1 |
| 5 | README positioning rewrite plus comparison table plus GIF | P1 | S | 1 |
| 6 | Fixtures-only public demo (GitHub Pages) | P1 | S | 1 |
| 7 | Docker image on GHCR plus compose file, listed on self-hosted catalogs | P1 | M | 1 |
| 8 | In-app Methodology page linking outputs to formulas | P1 | M | 1 |
| 9 | Launch: Show HN, Reddit, r/selfhosted | P1 | S | 1 (after 1–8) |
| 10 | Valuation file format `.mosa.json` (export and import) | P1 | S | 2 |
| 11 | Valuation card export (PNG/SVG) with attribution | P1 | M | 2 |
| 12 | Calibration backtest of P(value>price) with a published report | P1 | L | 2 |
| 13 | `mosa-engine` PyPI package plus notebooks | P2 | M | 2 |
| 14 | MCP server exposing valuation and Monte Carlo tools | P2 | M | 3 |
| 15 | Mosa Uncertainty Grade (distribution width maps to margin-of-safety bands) | P2 | M | 3 |
| 16 | Benchmark Mosa vs Alpha Spread, Morningstar and GuruFocus fair values on 30 tickers | P2 | M | 2 |
| 17 | Classroom "Monte Carlo DCF lab" pack | P3 | M | 3 |
| 18 | Hosted-tier feasibility study (licensed data cost vs price point) | P3 | S | 3 |

### Phase 0: legally shippable (about 1 week)
Items 1–3. Nothing gets promoted until the code has a licence and the top tickers produce credible numbers.

### Phase 1: launchable (2–3 weeks)
Items 4–9. The success metric is the first 500 GitHub stars and 50 issues or discussions from outside users.

### Phase 2: shareable and credible (1–2 months)
Items 10–13 and 16. Valuation files and cards create the loop. Calibration and benchmark results are the evidence behind "error bars you can trust."

### Phase 3: ecosystem (later)
Items 14, 15, 17, 18.

### Design sketches

**Valuation file (`.mosa.json`), v1:**
```json
{
  "schema": "mosa.valuation/1",
  "ticker": "AAPL",
  "created_at": "2026-11-20T10:00:00Z",
  "data_version": {"edgar_filed": "2026-10-31", "price_date": "2026-11-19", "rf_date": "2026-11-19"},
  "engine_version": "0.6.0",
  "assumptions": { "...": "same shape as the POST /api/valuation body" },
  "montecarlo": { "...": "same shape as the POST /api/montecarlo body", "seed": 42 },
  "result_summary": {"value_per_share": 0, "p_value_gt_price": 0, "percentiles": {"p5": 0, "p50": 0, "p95": 0}}
}
```
Import re-runs the engine and shows a diff if the current data version differs. This connects to the ideas doc's "why did it move" attribution.

**Valuation card (newsletter export), 1200×675:**
```
┌──────────────────────────────────────────────────────────────┐
│ AAPL · Apple Inc.                         Price $228 (Nov 19) │
│                                                              │
│  ▁▂▄▆█▇▅▃▂▁      histogram of value/share, price line │       │
│  P5 $150   P50 $205   P95 $290                               │
│                                                              │
│  P(value > price)  38%      Price at 62nd percentile          │
│  Breakeven: rev growth ≥ 7.9%/yr  ·  WACC ≤ 8.1%              │
│                                                              │
│  Assumptions: mosa.json ↗        Made with Mosa (open source) │
│  Data: SEC EDGAR · FRED · Yahoo (personal use) · Not advice   │
└──────────────────────────────────────────────────────────────┘
```
Rendered client-side from ECharts `getDataURL()` plus an SVG overlay. No server work needed.

**Mosa Uncertainty Grade (inspired by Morningstar's bands, but computed):**
```
dispersion  d = (P75 − P25) / P50
grade       Low d<0.25 · Medium <0.45 · High <0.70 · Very high <1.0 · Extreme ≥1.0
required MoS for "attractive" = {Low:20%, Medium:30%, High:40%, Very high:50%, Extreme:n/a}
```
Thresholds are placeholders to be calibrated in the backtest (item 12).

---

## Positioning risks
- **Monte Carlo is copyable.** If Alpha Spread ships it, the headline differentiator is gone. Openness and portability must already be visible by then.
- **"Self-hosted" caps the audience.** Most DIY investors will not run Docker. Without a hosted option (which licensed data makes expensive), Mosa stays a niche tool for enthusiasts. That is acceptable only if the goal is reputation and community, not revenue.
- **Probabilities invite scrutiny.** One viral bad call ("Mosa said 85% for X") can hurt more than a vendor's point estimate does. Calibration evidence must come before marketing claims.
- **US large and mid caps only, no financials.** Many value investors hunt in small caps and banks, which is exactly where Mosa is out of scope.

## Sources
1. CompleteTradersEdge, AlphaSpread Review 2026: https://completetradersedge.com/alphaspread-review/
2. Money Crashers, Simply Wall St review: https://www.moneycrashers.com/simply-wall-st-review/ ; Wall Street Survivor 2026 review: https://www.wallstreetsurvivor.com/simplywallst-review/
3. Simply Wall St company-analysis-model (GitHub docs): https://docsearch.algolia.com/mcp/docs/repo/simplywallst/company-analysis-model
4. GuruFocus pricing: https://www.gurufocus.com/pricing
5. Morningstar subscription cost: https://www.wallstreetsurvivor.com/morningstar-subscription-cost/
6. Morningstar Uncertainty Rating: https://morningstar.co.uk/uk/news/227180/what-is-the-morningstar-uncertainty-rating.aspx
7. Financer, Seeking Alpha Premium review: https://financer.com/invest/seeking-alpha-premium-review/
8. TIKR plan benefits: https://support.tikr.com/hc/en-us/articles/5365175244955 ; https://tikr.com/pricing
9. Koyfin Pro discontinuation: https://www.koyfin.com/help/pro-discontinuation/ ; PricingSaaS: https://pricingsaas.com/companies/koyfin
10. Stock Rover pricing guide: https://www.liberatedstocktrader.com/stock-rover-pricing-discounts/
11. Fiscal.ai pricing (Ryan O'Connell partner page, Oct 2026): https://ryanoconnellfinance.com/partner_discounts/fiscal-ai-promo-code/
12. valueinvesting.io: https://valueinvesting.io/
13. discountingcashflows.com: https://www.discountingcashflows.com/
14. Stockopedia (QuantRoutine review): https://quantroutine.com/tools/stockopedia/
15. Macrotrends Terms: https://www.macrotrends.net/terms
16. OpenBB licensing: https://docs.openbb.co/odp/python/faqs/license ; AGPL switch: https://openbb.co/blog/license-change-openbb-platform-goes-agpl/ ; pricing: https://openbb.co/pricing/
17. Monte Carlo valuation, the Damodaran way: https://summitstocks.substack.com/p/monte-carlo-valuation-the-damodaran
18. Finance Magnates on Broadridge self-directed data: https://www.financemagnates.com/forex/why-isnt-self-directed-the-same-as-active-and-how-is-retail-autonomy-reshaping-brokers/amp/ ; Walnut brokerage stats: https://walnutinvest.com/stats/brokerage-account-statistics
19. CFA Institute, Level I May 2025 results: https://www.cfainstitute.org/about/press-room/2025/cfa-program-results-level-i-may-2025 ; InvestmentNews, August 2025: https://www.investmentnews.com/practice-management/cfa-level-i-pass-rate-drops-to-43-as-ai-models-ace-final-exam/262425 ; May 2026: https://www.cfainstitute.org/about/press-room/2026/results-for-cfa-program-level-i-testing-may-2026
20. Stock Market Watch finance newsletters: https://stockmarketwatch.com/finance-newsletters
21. TBRC Investment Research Platform report: https://www.thebusinessresearchcompany.com/report/investment-research-platform-global-market-report ; Marketintelo: https://marketintelo.com/report/investment-research-platform-market
22. SEC Privacy and Security Policy, Website Dissemination: https://www.sec.gov/privacy
23. SEC, Accessing EDGAR Data: https://www.sec.gov/os/accessing-edgar-data
24. FRED DGS10: https://fred.stlouisfed.org/series/DGS10
25. FRED legal notices: https://fred.stlouisfed.org/legal/
26. Yahoo Developer Network API Terms: https://legal.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.html
27. yfinance on PyPI: https://pypi.org/project/yfinance
28. Intrinio, market data licensing guide: https://intrinio.com/blog/market-data-licensing-guide-for-fintechs ; EODHD commercial vs personal: https://eodhd.com/financial-apis/commercial-vs-personal-license-use
