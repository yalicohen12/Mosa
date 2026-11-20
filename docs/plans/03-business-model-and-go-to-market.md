# 03 - Business model and go-to-market

> **Tracking issue:** [#201](https://github.com/yalicohen12/Mosa/issues/201) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

Status: proposal (Nov 2026). Author role: business strategy. Not legal advice; the compliance section lists the questions to put to a securities lawyer, it does not answer them.

## TL;DR
1. **Recommended path: open-source core (AGPL-3.0) + free hosted "share a valuation" pages, then a cheap Pro/Creator subscription.** Everything else (B2B API, CFA prep, enterprise) is rejected or deferred behind data gates.
2. **The moat is not the DCF, it is the Monte Carlo "how wrong can I be" output made shareable.** Alpha Spread, Simply Wall St and GuruFocus all sell point estimates; none publishes a probability that value > price. A shareable page with that number is the acquisition engine.
3. **Data licensing is the business constraint, not compute.** Fundamentals come from SEC EDGAR (public, free). The only licensed piece Mosa needs is *end-of-day prices with display rights*. yfinance is personal-use only and cannot back any hosted or paid product.
4. **Unit economics work at small scale:** fixed cost of a hosted tier is about $250-450/month with a startup display licence (Tiingo-class), so breakeven is ~30-50 paying users at $10/month. With Massive (Polygon) Business at ~$2,000/month it needs ~225; do not start there.
5. **Before anything public: add a LICENSE, settle ownership between the two contributors, ship a "not investment advice" disclaimer, and remove the global-state endpoints (`PUT /peers`, in-process caches) that make the current app unsafe to host.**

---

## Contents
- [1. Starting point](#1-starting-point)
- [2. Competitor pricing benchmark](#2-competitor-pricing-benchmark)
- [3. Data costs: from yfinance to licensed data](#3-data-costs-from-yfinance-to-licensed-data)
- [4. The six paths, evaluated](#4-the-six-paths-evaluated)
- [5. Recommended path and pricing](#5-recommended-path-and-pricing)
- [6. Unit economics](#6-unit-economics)
- [7. Compliance](#7-compliance)
- [8. Product work the business needs](#8-product-work-the-business-needs)
- [9. Acquisition channels and launch plan](#9-acquisition-channels-and-launch-plan)
- [10. Metrics and KPIs](#10-metrics-and-kpis)
- [11. Phases and decision gates](#11-phases-and-decision-gates)
- [12. Risk register (devil's advocate)](#12-risk-register-devils-advocate)
- [13. Sources](#13-sources)

---

## 1. Starting point

What exists today, from a business point of view:

| Asset | State | Business relevance |
|---|---|---|
| Valuation engine (`app/engine/dcf.py`, `montecarlo.py`, `reverse.py`, `sensitivity.py`, `relative.py`) | Pure functions, vectorised MC (10k draws, Gaussian copula) | The product. Cheap to run, easy to expose read-only. |
| Data layer (EDGAR companyfacts, yfinance, FRED DGS10, Damodaran CSVs) | Works locally; `app/data/` not yet in git | EDGAR + FRED are reusable commercially. **yfinance is not.** |
| UI (`web/src/pages/Pages.tsx`, `components/MonteCarlo.tsx`, `Results.tsx`, `Relative.tsx`) | Polished charts, no persistence, assumptions not in the URL | Shareable state is missing, which blocks every growth loop. |
| API (`app/api/routes.py`, `relative.py`) | Single-user. `_ctx` dict cache (routes.py:31), `_cache` (relative.py:15), `PUT /companies/{t}/peers` writes a global `peers.json` | Hosting it as-is lets any visitor change everyone's peer set. |
| Legal | No `LICENSE` file; 6 commits by two authors; no disclaimer string anywhere in `web/src` or `app/` | "All rights reserved" by default, owned jointly. Must be settled before an open-source launch or any revenue. |
| Positioning | `docs/goal/vision.md`: "Monte Carlo is our differentiator; Alpha Spread has no documented equivalent." `scope.md` puts multi-user, auth and hosting out of scope. | Any path except "stay personal" means formally revising `scope.md`. |

The ideas doc (`origin/docs/ideas:docs/roadmap/ideas.md`) lists product features (snapshots, watchlist, backtest, screener, shareable read-only URL). It has no view on who pays. This plan picks which of those ideas earn money or users and in what order: **shareable URL first, backtest second (it is the trust story), snapshots/watchlist third (they are the retention story).**

## 2. Competitor pricing benchmark

Prices gathered Nov 2026 from vendor pages and reviews. Several sources conflict; ranges are shown where they do. Verify before publishing any comparison table.

| Product | Free tier | Paid tiers (USD) | Has MC / probability of value > price? | Notes |
|---|---|---|---|---|
| Alpha Spread (Mosa's stated model) | 3 stocks/week | Premium ~$12/mo annual ($144/yr, 15 stocks/wk); Unlimited ~$20/mo annual ($240/yr) | No | Direct comparison. 7-day trial. |
| Simply Wall St | Limited | Premium ~$131/yr; Unlimited ~$258/yr | No (snowflake, single fair value) | Strong retail brand, mobile. |
| Seeking Alpha | Articles limited | Premium $239-299/yr; Pro ~$2,400/yr | No | Content and quant ratings, not modelling. |
| GuruFocus | Limited | Premium ~$424/yr; Plus ~$1,273/yr | No (GF Value, DCF calculator) | Value-investor audience, expensive. |
| Stock Rover | Free | $7.99 / $17.99 / $27.99 per month (Essentials / Premium / Premium Plus) | No | Screener-heavy. |
| Koyfin | Free | Plus $39/mo, Pro $79/mo (annual billing) | No | Terminal-lite, charts. |
| Fiscal.ai (ex FinChat) | Limited | Pro ~$49/mo, Max ~$99/mo (older tiers $24/$64) | No | AI + data. |
| Wall Street Prep (education) | - | Premium Package ~$499 one-off | n/a | Teaches DCF in Excel. |
| Kaplan Schweser CFA L1 | - | $429-1,499 per level | n/a | Exam prep incumbent. |

Reading the table:
- **The retail valuation price band is $10-25/month ($130-300/year).** A newcomer cannot charge above Alpha Spread Unlimited ($240/yr) without a big reason.
- **Nobody in that band sells uncertainty.** That is the one claim Mosa can own: "Not one fair value. A distribution, and the odds you lose money."
- **Education pricing is per course, not per month, and much higher ($400-1,500).** It is a different business with different costs (content, instructors, accreditation).

## 3. Data costs: from yfinance to licensed data

### 3.1 What Mosa actually consumes
Mapped from `routes.py::_build` and the data docs:

| Input | Source today | Commercial status | Replacement need |
|---|---|---|---|
| Fundamentals (10-K/10-Q XBRL) | SEC EDGAR companyfacts | US government data, free to reuse. Fair-access policy: identifying User-Agent, max 10 requests/second | **None.** Keep EDGAR. This is Mosa's biggest cost advantage over Alpha Spread-style competitors who license fundamentals. |
| Risk-free rate | FRED DGS10 (H.15) | Federal Reserve data, free | None. |
| ERP, industry betas/multiples | Damodaran CSVs (optional) | Freely published by NYU Stern; attribute | None; credit him on the page. |
| Daily prices, splits, dividends, 5y weekly history, beta vs SPY, 52w range, sector/industry | **yfinance** | **Personal use only.** The yfinance README says so; Yahoo's terms bar earning income from the data without written permission | **Yes**, for any hosted or paid product. |
| Peer multiples (relative valuation) | EDGAR fundamentals + yfinance prices | Price part needs licence | Same price licence covers it. |

So the licensed need is narrow: **end-of-day prices + corporate actions + sector classification, with display rights.** No real-time, no fundamentals, no consensus estimates. That is the cheapest class of market-data licence there is.

### 3.2 Vendor options (Nov 2026)

| Vendor | Personal plans | Internal commercial | Display / redistribution (what a hosted Mosa needs) | Fit |
|---|---|---|---|---|
| Massive (formerly Polygon.io) | Stocks Starter $29, Developer $79, Advanced $199 /mo (non-professional) | Business plan required even for internal company use | Stocks Business ~$1,999-2,499/mo (sources disagree); includes display | Clean licence, too expensive pre-revenue. |
| Tiingo | Power ~$30/mo | ~$50/mo, internal only, no redistribution | Contact sales; quoted fundamentals redistribution ~$200/mo startup, ~$500/mo enterprise. EOD price redistribution is quote-based | **Best first candidate.** Ask for an EOD-only display quote. |
| EODHD | All-In-One $99.99/mo ($83/mo annual) | Commercial internal $399/mo | Enterprise $2,499/mo; bespoke from $399/mo | Viable second quote. |
| Financial Modeling Prep | Starter $29, Premium $69, Ultimate $139 /mo (personal; ~$19/$49/$99 annual) | - | Enterprise "data display and redistribution", custom pricing | Good BYO-key option; display needs a custom deal. |
| yfinance | Free | Not allowed | Not allowed | Self-hosted, personal use only. |

### 3.3 The licensing trick: bring your own key (BYOK)
For the self-hosted open-source build, Mosa never redistributes data: each user runs their own server and fetches with **their own** key. That keeps the open-source path legal at zero cost to us, and stops depending on yfinance surviving.

Design (backend, Controller -> Service -> Repository):
```python
# app/data/prices/provider.py
class PriceProvider(Protocol):
    name: str
    licence: Literal["personal", "internal", "display"]
    def daily_bars(self, ticker: str, start: date) -> list[Bar]: ...
    def corporate_actions(self, ticker: str) -> list[Action]: ...
    def profile(self, ticker: str) -> Profile: ...      # sector, industry, shares-out fallback

# selected by env: PRICE_PROVIDER=yfinance|tiingo|fmp|eodhd|massive, PRICE_API_KEY=...
```
`GET /api/health` reports the provider and its licence class. The hosted build refuses to start if `licence != "display"` (one guard against accidentally serving Yahoo data publicly).

## 4. The six paths, evaluated

Scores are 1-5. "Fit" = fits two part-time builders with no capital.

### 4.1 Stay personal / open-source (no revenue)
- **Revenue model:** none. Optional GitHub Sponsors (expect $0-200/month).
- **Pricing:** free.
- **Unit economics:** $0 cost to us with BYOK; users carry their own data cost.
- **Compliance:** lightest. Software publisher, not adviser. Needs LICENSE + disclaimer.
- **Acquisition:** GitHub, Show HN, r/selfhosted, r/ValueInvesting.
- **Verdict:** the right **Phase 1**, the wrong end state if the authors want income. It builds the reputation and the user base that every other path needs. Fit 5, revenue 1.

### 4.2 Open-core
- **Revenue model:** AGPL core free; paid commercial licence for firms that want to embed it closed-source, plus paid "pro modules" (portfolio MC, screener, backtest reports).
- **Pricing:** commercial licence $1,000-3,000/yr per firm; pro modules folded into the hosted Pro tier rather than sold as self-hosted add-ons.
- **Unit economics:** near-zero marginal cost, but tiny market: few firms embed a retail valuation tool.
- **Compliance:** like 4.1, plus a CLA so the two owners can dual-license contributions.
- **Verdict:** useful as **licence hygiene** (AGPL + CLA keeps the hosted option exclusive), not as the revenue engine. Fit 4, revenue 2.

### 4.3 Hosted SaaS freemium
- **Revenue model:** subscription.
- **Pricing:** see section 5. Pro at $10/mo or $96/yr, under Alpha Spread Unlimited ($240/yr) and Simply Wall St Unlimited (~$258/yr).
- **Unit economics:** fixed licence cost dominates (section 6). Compute per user is negligible because all valuations are per ticker and cacheable.
- **Compliance:** needs the publisher-exclusion posture (section 7), ToS, privacy policy, a display data licence.
- **Acquisition:** SEO on `/c/{ticker}` pages, share pages, FinTwit.
- **Verdict:** the **main revenue path**, but only after share pages prove demand for free. Crowded market; win on the MC angle or not at all. Fit 3, revenue 3.

### 4.4 Education product (courses, CFA prep, MC explainers)
- **Revenue model:** per-course sale or institutional seat licence.
- **Pricing:** consumer course $49-149; university licence ~$10-20/student/term or $1,000-2,000 per course section per year.
- **Unit economics:** high margin per sale, but the cost is content production (dozens of hours per course) and sales cycles with universities (semester-long).
- **Compliance:** "CFA" is a CFA Institute trademark; prep providers follow its usage guidelines. No adviser risk.
- **Verdict:** **CFA prep: no.** Schweser at $429-1,499 and free content everywhere; Mosa adds nothing to the exam. **"Explain mode" + university licence: yes, later (Phase 3).** Mosa's interactive reverse DCF, tornado and MC are exactly what a corporate-finance lecturer wants to project in class, and Wall Street Prep's $499 shows people pay for DCF teaching. Treat MC explainers as **content marketing** first; sell seats only after a pilot instructor uses it. Fit 3, revenue 2.

### 4.5 Newsletter / creator tooling (embeds, shareable valuation pages)
- **Revenue model:** freemium. Sharing and embeds are free with a Mosa watermark (that is the growth loop); paid Creator tier removes branding, adds custom domains/themes, view analytics, and saved scenario libraries.
- **Pricing:** Creator $29/mo or $290/yr. Benchmark: creators already pay $40-80/mo for Koyfin to make charts for their posts.
- **Unit economics:** share pages are static snapshots (assumptions + result JSON + OG image), so a viral page costs bandwidth, not compute. Display licence matters: a snapshot page shows a historical price, which most display licences cover; confirm with the vendor.
- **Compliance:** the creator owns the opinion. ToS must require creators to disclose positions; Mosa must not curate or promote specific tickers (keeps it impersonal).
- **Verdict:** **the best acquisition engine and the best early revenue.** Substack/Ghost/X writers publishing "my DCF on $NVDA" need a credible, interactive artefact. Every embed is a backlink and an ad. Fit 4, revenue 3, growth 5.

### 4.6 B2B API
- **Revenue model:** usage-based valuation API (value-per-share, MC percentiles per ticker).
- **Pricing:** would have to sit beside FMP ($29-139/mo) which already sells DCF endpoints.
- **Unit economics:** worst of all paths. Serving prices or derived values to third parties needs the most expensive redistribution licence class (Massive Business ~$2,000+/mo, EODHD Enterprise $2,499/mo) before the first customer.
- **Verdict:** **reject** until a paying customer asks for it. Re-evaluate only if Gate C is met and inbound requests appear. Fit 1, revenue 2.

### Summary

| Path | Revenue potential (yr 2) | Upfront cost | Time to first $ | Strategic value | Decision |
|---|---|---|---|---|---|
| 4.1 Personal / OSS | ~$0 | ~$0 | n/a | Reputation, users, feedback | **Do now** |
| 4.2 Open-core | $0-10k | Lawyer for CLA | 6-12 mo | Protects hosted option | Do the licence part only |
| 4.3 Hosted freemium | $10-60k | Data licence $200-500/mo | 4-6 mo | Core revenue | **Do after Gate A** |
| 4.4 Education | $5-30k | Content time | 9-12 mo | Credibility, durable SEO | Content now, seats after Gate C |
| 4.5 Creator tooling | $10-50k | Same as 4.3 | 4-6 mo | **Growth loop** | **Do first among paid** |
| 4.6 B2B API | unknown | $2k+/mo licence | 12 mo+ | Low | Reject for now |

Revenue figures are scenarios, not forecasts: e.g. $36k/yr = 300 Pro at $10/mo.

## 5. Recommended path and pricing

**One sentence:** open-source the engine under AGPL, launch a free hosted site whose only job is shareable valuation pages, then charge creators and power users once those pages spread.

Why this order: the free share page is simultaneously the open-source demo, the SEO surface, the creator hook and the validation of the MC claim. It needs a display licence for EOD prices but no auth, no billing and no per-user DB.

### Tiers (hosted, Phase 2+)

| | Free | Pro | Creator |
|---|---|---|---|
| Price | $0 | **$10/mo or $96/yr** | **$29/mo or $290/yr** |
| Anchor | Alpha Spread free = 3 stocks/week | Undercuts Alpha Spread Unlimited ($240/yr) and Simply Wall St Unlimited (~$258/yr) | Below Koyfin Pro ($79/mo), which creators use for charts today |
| Tickers | All supported (S&P 500 + mid caps first) | All | All |
| DCF + reverse DCF + heatmap | Yes | Yes | Yes |
| Monte Carlo | Default distributions, 2,000 draws, 5 runs/day | Custom distributions, 10,000 draws, unlimited | Same as Pro |
| Saved valuations / snapshots / "why did it move" | 3 | Unlimited | Unlimited |
| Watchlist + alerts | - | Yes | Yes |
| Share pages | Yes, Mosa-branded | Yes | **Unbranded, custom theme, view analytics** |
| Embeddable widget (iframe) | Branded, 1 per account | Branded | **Unbranded, unlimited** |
| Backtest report for default assumptions | Public summary | Per-ticker | Per-ticker |

Rules behind the tiers:
- **Never paywall the share page or the core DCF.** They are the acquisition engine.
- **Meter Monte Carlo, not tickers.** Ticker limits (Alpha Spread's model) annoy exactly the users who would share. MC draws are the expensive-looking, differentiated thing; making it feel premium costs nothing.
- **Annual = 20% off.** Industry norm (Koyfin, Stock Rover, Alpha Spread all discount annual).
- **Launch price with a "founding member" lock** ($72/yr for the first 200 Pro) to create urgency at the Show HN moment.

Self-hosted OSS stays fully featured (no crippled community edition). The hosted product sells convenience, licensed data, persistence and sharing.

## 6. Unit economics

Assumptions (state them so they can be broken):

| Item | Value | Basis |
|---|---|---|
| Hosting (1 VPS/small k8s node, Postgres/SQLite, CDN for share pages) | $30-80/mo | Small cloud box; the engine is numpy and per-ticker cacheable |
| Price data, display licence | **$200-400/mo** (Tiingo/EODHD-class quote) | Section 3.2; must be confirmed by quote |
| Alternative: Massive Business | ~$2,000/mo | Section 3.2 |
| Email, monitoring, domain | ~$30/mo | |
| Payment fees | 2.9% + $0.30 per charge (Stripe-class) | Annual billing cuts the fixed part |
| Lawyer review (one-off) | budget $1-3k | ToS, disclaimer, publisher posture |

Compute per valuation: a 10k-draw MC is one vectorised `dcf_core` call; estimate well under a second of CPU. Nightly precompute for ~600 tickers = ~600 EDGAR calls (within the 10 req/s fair-access limit in about a minute) plus 600 price calls. **Marginal cost per free user is effectively zero** as long as default valuations are cached per ticker per day and only custom MC runs hit the CPU (that is why the free tier caps MC runs/day).

Breakeven:

```
fixed/month       = hosting 60 + data 300 + misc 30           = $390
net per Pro (mo)  = 10 - (0.029*10 + 0.30)                    = $9.41
net per Pro (yr)  = (96 - (0.029*96 + 0.30)) / 12             = $7.74/mo
blended net ~ $8.50/mo  ->  breakeven = 390 / 8.5             = ~46 paying users
with Massive Business: (60 + 2000 + 30) / 8.5                 = ~246 paying users
Creator counts ~3.4x a Pro.
```

Funnel needed for breakeven at 46 payers, assuming 2-3% free-to-paid (typical prosumer freemium): **1,500-2,300 registered free users**. Reachable inside 6 months if Show HN and one creator partnership land. The Massive scenario needs ~10k registered users; do not sign a $2k/month licence before ~150 payers.

**CAC:** all channels in this plan are organic (HN, Reddit, FinTwit, share-page loops, SEO). Paid ads in finance cost a lot per click and target traders, not modellers; **no paid acquisition until LTV is measured.** Rough LTV at 30% annual churn on annual plans: $96 x ~2.5 years ~ $240 gross, so even $20-40 CAC would be fine, but there is no need to buy it.

## 7. Compliance

### 7.1 Investment Advisers Act (US)
The risk: someone who, for compensation, advises others about the value of securities is an "investment adviser" under the Advisers Act section 202(a)(11) unless excluded. Lowe v. SEC (1985) held that the exclusion for publishers of "bona fide ... financial publications of general and regular circulation" covers impersonal publications: disinterested analysis, not tailored to an individual, not touting securities the publisher holds, published regularly. Later cases have applied it to online publishers.

Mosa's posture should stay inside that exclusion by design:

| Do | Don't |
|---|---|
| Present outputs as "value under **your** assumptions" (already the vision: "the user owns the assumptions") | Label stocks "Buy" / "Strong buy" or rank "top picks" |
| Show the same tool and defaults to everyone | Personalise recommendations to a user's portfolio, risk tolerance or goals (be careful with the planned portfolio view: show math, not "you should sell X") |
| Publish a methodology page and the backtest of default assumptions | Run a "Mosa picks" newsletter where the owners hold the stocks |
| Disclose that defaults are history-based estimates; show data-quality flags (already in `data_quality`) | Hide data gaps (e.g. the partial D&A for MSFT/AVGO/ORCL/AMD) |
| Require creators to disclose positions in ToS | Curate or promote creators' calls on the homepage |

Mandatory copy (P0), on every page footer and above MC results:
> Mosa is an educational and analytical tool. Results depend on assumptions you choose or accept and on data that may be incomplete or wrong. Nothing here is investment advice or a recommendation to buy or sell any security.

Lawyer questions (one paid hour before charging money): does a paid hosted tool with per-user saved valuations and alerts stay within the publisher exclusion; state-level adviser rules; whether alerts tied to a user's own thresholds count as personalised advice; non-US exposure (the operators' home jurisdiction and EU users).

### 7.2 Data licences
- **yfinance / Yahoo:** personal use only. Allowed in the self-hosted build as a user-chosen default; **forbidden in anything hosted by us**, including a free demo. The hosted build must use a display-licensed provider (section 3.3 guard).
- **EDGAR:** free reuse; must send an identifying User-Agent and stay under 10 req/s. Nightly batch must rate-limit and back off.
- **FRED (DGS10):** free. **Damodaran:** free, credit the source.
- **Share pages and embeds** display a price snapshot: confirm with the vendor that "non-real-time display on a public web page and third-party embeds" is covered. This is the clause to negotiate.

### 7.3 Software licence and ownership
- No `LICENSE` file today; two authors. Decide jointly and in writing: **AGPL-3.0 + a simple CLA** (keeps the right to run a closed hosted service and to dual-license), or MIT if the authors only want adoption. Recommendation: AGPL + CLA.
- A short founders' agreement on who owns the hosted product, the domain and revenue split, before the first dollar.

### 7.4 Privacy and payments
Hosted tier collects emails and saved valuations: privacy policy, account deletion, data export (GDPR if EU users sign up). Use a merchant-of-record payment provider (Paddle/Lemon Squeezy class) to offload VAT/sales tax for a two-person team, at a higher fee than Stripe; acceptable at this scale.

## 8. Product work the business needs

Only items that unlock revenue, trust or growth. Engineering details belong in the architecture plan; these are the business-critical ones.

| # | Item | Why (business) | Priority | Effort |
|---|---|---|---|---|
| B1 | `LICENSE` + `NOTICE` + CLA decision | Cannot launch OSS or take money without it | P0 | S |
| B2 | Disclaimer component + methodology page | Publisher-exclusion posture; trust | P0 | S |
| B3 | `PriceProvider` abstraction, BYOK, licence guard | Unlocks hosting; removes yfinance dependence | P1 | M |
| B4 | Shareable valuation URL (assumptions encoded, read-only) | The growth loop; also on the ideas list | P1 | S |
| B5 | Static share pages with OG image (`/v/{id}`) | Makes shares look good on X/Reddit/Substack | P1 | M |
| B6 | Multi-tenant safety: per-user peer overrides, bounded caches | `PUT /peers` (relative.py:76) mutates global state; `_ctx` (routes.py:31) and `_cache` (relative.py:15) are unbounded | P1 | M |
| B7 | Public backtest of default assumptions | The answer to "why trust your numbers"; best launch content | P1 | M |
| B8 | Privacy-respecting analytics (self-hosted Plausible-class) on hosted build | Every gate below is measured by it | P1 | S |
| B9 | Embeddable widget (iframe, sized cards: MC histogram, football field, reverse DCF) | Creator tier | P2 | M |
| B10 | Accounts, saved valuations, billing, MC metering | Paid tiers | P2 | L |
| B11 | Explain mode (inline "why" for WACC, terminal value, copula) | Education wedge + SEO | P2 | M |
| B12 | University pilot kit (classroom mode, preset cases) | Education revenue | P3 | M |
| B13 | B2B API demand probe (landing page + waitlist only) | Cheap test before any licence spend | P3 | S |

Share page wireframe (B4/B5):
```
+--------------------------------------------------------------+
| NVDA  NVIDIA Corp                     as of 2026-11-19 close  |
| Price $X     Base value $Y     Margin of safety Z%            |
|                                                              |
|  [ MC histogram: value per share, price line, P25..P75 band ] |
|  P(value > price) = 41%      "Priced for 28%/yr growth" (rev)|
|                                                              |
|  Key assumptions (author's):  growth 22%->4%, margin 55%,     |
|  WACC 9.8%, terminal 3%      [Open in Mosa and change them]  |
|                                                              |
|  by @author  - Made with Mosa - Not investment advice        |
+--------------------------------------------------------------+
```
The "Open in Mosa and change them" button is the loop: reader becomes user.

API shape (B4/B5):
```
POST /api/shares           body: {ticker, assumptions, mc_config?}  -> {id, url}
GET  /api/shares/{id}      -> {ticker, assumptions, result, mc_summary, price_asof, created_at}
GET  /v/{id}               -> server-rendered HTML + og:image (no JS required to read)
```
Shares are immutable snapshots: re-running on today's data is a separate "re-value" action (this is also the seed of ideas.md "why did it move").

## 9. Acquisition channels and launch plan

| Channel | Motion | Why it fits | Confidence |
|---|---|---|---|
| Show HN | Launch spike, OSS | Self-hosted, EDGAR-only, numpy MC: HN likes all three | High for a spike, low for retention |
| r/ValueInvesting, r/SecurityAnalysis, r/stocks | Community, content-first | Readers already post DCFs; check each sub's self-promotion rules and lead with a teardown, not a link | Medium |
| r/selfhosted, r/Python | OSS adoption | Docker-compose one-liner + BYOK | Medium |
| FinTwit / X | Content + share pages | Post "what is $TICKER priced for?" reverse-DCF cards on trending names after earnings | Medium-high |
| Substack / Ghost finance writers | Partnership, Creator tier | They need credible visuals; give 10 writers free Creator for a year | **High leverage** |
| YouTube valuation channels | Sponsorship-free collaboration | Mid-size (10-100k) channels doing live DCFs; offer the MC view as a segment | Medium |
| SEO | Long tail | `/c/{ticker}` + "{ticker} intrinsic value Monte Carlo" + explainer pages | Slow, compounding |
| Universities | Direct, later | Lecturers in corporate finance/valuation | Low until pilot |

Path to users:
- **First 10:** the authors' own network + 10 hand-picked writers/analysts given Creator access; weekly calls.
- **First 100:** Show HN + one r/ValueInvesting teardown post + backtest write-up.
- **First 1,000:** share pages compounding through creators, earnings-season FinTwit cards, SEO on 600 ticker pages.

Launch sequence (Phase 1, ~6 weeks after B1-B5, B7 ship):

| Week | Action | Asset |
|---|---|---|
| -2 | Seed 10 creators; collect 3 published share pages | Creator invites |
| -1 | Publish backtest essay: "We backtested our default DCF on N stocks since 2012" | Blog post + share pages |
| 0 Tue | **Show HN**: "Show HN: Mosa - open-source stock valuation with Monte Carlo (how wrong can you be?)" | Repo, demo, docker-compose |
| 0 Wed-Thu | Reddit teardown posts (one per sub, different tickers, value first) | Share pages |
| 1-4 | FinTwit: 3 reverse-DCF cards per week on trending tickers; earnings-week specials | OG cards |
| 2 | Pitch 5 YouTube channels with a ready-made MC segment | Short screen recording |
| 4 | Retro against Gate A | Analytics |

## 10. Metrics and KPIs

North star: **weekly share-page views from people who did not create the page** (measures the loop, not vanity traffic).

| Stage | Metric | Target by Gate |
|---|---|---|
| Acquisition | GitHub stars; unique visitors; share-page external views/week | A: 1,000 stars, 2,000 external views/wk |
| Activation | % of new visitors who change one assumption **and** run MC in first session | A: 25% |
| Loop | Shares created/week; "Open in Mosa" click-through from share pages | A: 50 shares/wk; 5% CTR |
| Retention | W4 return rate of activated users | B: 20% |
| Revenue | Free-to-paid conversion; MRR; Creator share of MRR | B: 2%; $500 MRR. C: $3k MRR |
| Unit economics | Data + hosting cost / MRR | C: < 30% |
| Trust | Data-quality flag rate on top 600 tickers; backtest error band published | Every release |

Instrumentation: B8 events `assumption_changed`, `mc_run`, `share_created`, `share_viewed{external}`, `share_opened_in_app`, `signup`, `checkout`.

## 11. Phases and decision gates

```
Phase 0 (2-3 wks)   Hygiene: LICENSE, ownership, disclaimer, multi-tenant fixes
        |
Phase 1 (6-10 wks)  OSS launch + free hosted share pages (display-licensed EOD prices)
        |-- Gate A (8 wks after launch) -------------------------------------------+
        |   >=1,000 stars AND >=2,000 external share views/wk AND activation >=25% |
        |   FAIL -> stay personal/OSS; stop paying for licence; keep BYOK          |
        |                                                                          |
Phase 2 (2-3 mo)    Accounts, billing, Pro + Creator, embeds, snapshots/watchlist  |
        |-- Gate B (3 mo after paid launch) ---------------------------------------+
        |   >=2% free->paid AND >=$500 MRR AND W4 retention >=20%                  |
        |   FAIL -> drop Pro, keep Creator only (or sunset hosted)                 |
        |                                                                          |
Phase 3 (6 mo+)     Education pilot (1-2 courses), explain mode; screener/portfolio|
        |-- Gate C: >=$3k MRR AND data cost <30% MRR -------------------------------+
            PASS -> consider Massive-class licence (more tickers, intraday), API probe
```

Effort: Phase 0 = S items; Phase 1 = M (share pages, provider abstraction, backtest); Phase 2 = L (auth, billing, metering); Phase 3 = M per course.

What I would **not** do: build auth/billing before Gate A; sign any licence over ~$500/mo before Gate B; build CFA prep; build the B2B API.

## 12. Risk register (devil's advocate)

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| "Monte Carlo" is a feature, not a product; Alpha Spread or Simply Wall St copies it in a quarter | Medium | High | Win on openness (OSS, methodology, public backtest) and on the creator loop, which incumbents' closed models do not serve |
| Retail users do not understand distributions; the MC view confuses more than it helps | Medium | High | Explain mode (B11); lead share pages with one number ("41% chance it's worth more than today's price") |
| Default assumptions are visibly wrong for famous tickers (partial D&A for MSFT/AVGO/ORCL/AMD; loose AAPL peers) and a viral share gets ridiculed | High | High | Fix known data issues before launch; show data-quality flags on share pages; backtest published up front |
| Data vendor refuses public display/embed rights at startup pricing | Medium | High | Get two quotes (Tiingo, EODHD) before Phase 1; fall back to "share page shows value only, price shown via a licensed widget" |
| Yahoo breaks yfinance; self-hosted users churn | High (has happened before) | Medium | BYOK providers (B3) |
| Regulatory: alerts/portfolio features read as personalised advice | Low-Medium | High | Section 7.1 rules; lawyer hour before Phase 2 |
| Two founders, part-time, no LICENSE: disagreement on direction or ownership | Medium | High | Phase 0 founders' agreement |
| Free hosted site attracts scraping/abuse (MC is CPU) | Medium | Low-Medium | Per-IP rate limit, cached defaults, MC run caps |
| Narrow universe (US large/mid, no financials until phase 5): users ask for banks, ADRs, small caps | High | Medium | Say so on the landing page; phase 5 residual income raises coverage; don't promise breadth |

## 13. Sources
Prices checked Nov 2026; conflicting sources noted inline.
- Alpha Spread pricing: https://alphaspread.com/service-pricing ; https://kb.alphaspread.com/hc/en-us/articles/24406067735697-Subscription-Plans ; https://www.webfolio.to/tools/alpha-spread
- Simply Wall St / GuruFocus (via a competitor's comparison, treat with care): https://www.stockrover.com/?p=46607 ; https://www.stockrover.com/?p=46608
- Seeking Alpha: https://financer.com/invest/seeking-alpha-premium-review/ ; https://freenance.io/products/seeking-alpha-review-2026-premium-pro-subscription-worth-it/
- Stock Rover: https://tradingtoolshub.com/blog/stock-rover-pricing-guide-2026/ ; https://www.liberatedstocktrader.com/stock-rover-pricing-discounts/
- Koyfin: https://www.koyfin.com/pricing-llm-info/ ; https://costbench.com/software/financial-data-terminals/koyfin/
- Fiscal.ai: https://www.matchmybroker.com/tools/fiscal-ai-review ; https://www.wallstreetzen.com/blog/finchat-io-fiscal-ai-review/
- Financial Modeling Prep: https://site.financialmodelingprep.com/api/pricing-md ; https://site.financialmodelingprep.com/pricing-plans?planType=commercial
- EODHD: https://eodhd.com/pricing ; https://eodhd.com/commercial-pricing
- Tiingo: https://api.tiingo.com/documentation ; https://api.tiingo.com/products/fundamental-data-api
- Massive (Polygon.io): https://massive.com/pricing ; https://massive.com/business-stocks ; https://massive.com/compare/massive-vs-tiingo
- yfinance terms: https://raw.githubusercontent.com/ranaroussi/yfinance/main/README.md ; https://massive.com/compare/massive-vs-yfinance
- Lowe v. SEC, 472 U.S. 181 (1985): https://www.law.cornell.edu/supremecourt/text/472/181 ; publisher exclusion applied to an online publisher: https://www.gtlaw.com/ja/insights/2024/8/no-need-for-seeking-alpha-to-seek-registration
- Education: https://www.schweser.com/cfa/level-1/study-packages ; https://wallstreetprep.com/self-study-programs/premium-package
