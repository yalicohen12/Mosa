# Decisions (ADR log)

## 001 – FastAPI instead of Flask
User requirement. Gives pydantic validation of assumptions, auto OpenAPI docs, async fetching. Flask code is removed in phase 0.

## 002 – Frontend: Vite + React + TypeScript + ECharts
- The UI is dense interactive state (many linked sliders/inputs, tabs, 6+ chart types). That favours a component framework over server-rendered HTML + HTMX, where each slider tweak would need bespoke partial-swap plumbing.
- React over Vue/Svelte: largest ecosystem for chart/table wrappers and the best AI/tooling support. Svelte would also work; no strong reason to switch.
- ECharts over Plotly/Chart.js: handles heatmap, histogram, floating-bar football field, tornado and dark mode natively, with good performance and a smaller bundle than Plotly.
- Rejected: Streamlit/Dash (fast to start but limited layout control, hard to match Alpha Spread polish); Next.js (SSR/routing not needed for a local tool).

## 003 – Valuation math only in Python
No TS port. Round trip to localhost is negligible vs. cost of two implementations drifting apart. Revisit only if latency becomes noticeable.

## 004 – SQLite + files for cache
Single-user, local. No Postgres.

## 005 – Financials via residual income, scheduled after non-financials
Same engine interface and Monte Carlo, different model and inputs. Tracked in [roadmap](../roadmap/todo.md).

## 006 – Monte Carlo uses correlated draws and constraints
Gaussian copula over inputs; reject/clamp draws where WACC ≤ terminal growth or g ≥ risk-free rate. See [monte-carlo](../models/monte-carlo.md).

## 007 – Share count fallback (decided 2026-11-20)
Diluted shares = latest weighted-average diluted shares from EDGAR when option/RSU detail is missing (basic + data-quality flag if diluted is missing, e.g. XOM). Treasury-method dilution is a later refinement.

## 008 – Loss-making companies (decided 2026-11-20)
v1 applies zero tax on negative EBIT; no NOL/loss-carryforward modelling. Backlog item if it matters for turnaround names.

## 009 – Leases (decided 2026-11-20)
Operating and finance lease liabilities are treated as debt: subtracted in the EV→equity bridge, and the lease interest component is added back to EBIT so lease cost is not counted twice. Where lease interest is not separable, flag `lease_interest_approx` and use lease liability × Kd. Note: some debt tags (`LongTermDebtAndCapitalLeaseObligations`) already include finance leases; do not add them again (see [tag-mapping](../data/tag-mapping.md)).

## 010 – CIK changes, e.g. XOM (decided 2026-11-20)
Small manual override table (`app/data/cik_overrides.py`: ticker → CIK). The resolver also flags any CIK with no `Assets` facts so new cases are noticed, rather than auto-following.

## 011 – Leases in relative-valuation EV (decided 2026-11-20)
Relative multiples use EV = market cap + total debt + NCI + preferred - cash&investments, with operating leases excluded (unlike the DCF bridge in ADR 009). US-GAAP EBITDA/EBIT are after operating lease cost, so excluding the liability keeps numerator and denominator consistent, and it matches `historical_multiples`. Implied prices use the identical bridge, so a company's own multiple round-trips to its price.

## 012 – Tailwind CSS + shadcn/ui for the web UI (decided 2026-11-20, supersedes the "plain CSS, no component library" note)
The product owner chose shadcn/ui, which means Tailwind CSS (v4, Vite plugin) and Radix primitives copied into `web/src/components/ui/`. Reasons: accessible widgets (tabs, popover, select, combobox, toggle group, toast) without hand-rolling ARIA and keyboard behaviour, and our tokens already used shadcn names. Consequences: component styling is utility classes; colours come from the existing hex tokens through `@theme inline` (light/dark and domain colours unchanged, contrast ratios unchanged); Radix packages are imported individually and heavy optional pieces (toasts, select, tooltip, search dialog internals) stay out of the company route's first load; `cn` uses a reduced tailwind-merge config to save ~7 kB gzip. Cost: the company route's first-load JS grows from 112 kB to about 153 kB gzip (Search 100 to 126 kB); budgets are tracked in [frontend](frontend.md). Not adopted: a Slider (native range kept), Dialog/Sheet until a screen needs one.
