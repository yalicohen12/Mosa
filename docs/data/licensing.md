# Data licensing

Where Mosa's data comes from, on what terms, and which deployments those terms allow. Mosa is a self-hosted tool in which each install fetches its own data (ADR 012). That is the deployment these terms clearly permit. This page is the boundary to check before any hosted or paid version. It is a summary of published terms, not legal advice.

| Source | Used for | Terms | Self-hosted, personal | Hosted, free | Hosted, paid |
|---|---|---|---|---|---|
| **SEC EDGAR** (XBRL company facts, submissions, frames) | Financial statements, share counts, filing dates, the company universe | Information on sec.gov "is considered public information and may be copied or further distributed by users" ([SEC website policy](https://www.sec.gov/privacy)). Automated access must declare a User-Agent with a contact and stay at or below 10 requests per second ([Accessing EDGAR data](https://www.sec.gov/os/accessing-edgar-data)); Mosa caps itself at 8. | Yes | Yes, with attribution, caching and rate limits | Yes |
| **FRED**, series DGS10 | Risk-free rate | The series is tagged "Public Domain: Citation Requested"; the source is the Board of Governors of the Federal Reserve System, H.15 ([DGS10](https://fred.stlouisfed.org/series/DGS10)). FRED's restrictions on commercial redistribution apply to copyrighted third-party series only ([FRED legal notices](https://fred.stlouisfed.org/legal/)). | Yes | Yes, with citation | Yes, with citation |
| **Yahoo Finance** via `yfinance` | Prices, price history (beta, point-in-time multiples), sector and industry, peer data | The Yahoo API licence is "non-sublicenseable, revocable" and forbids deriving income from the APIs or using them in a competing product ([Yahoo API terms](https://legal.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.html)). `yfinance` is an unofficial library intended for personal and research use ([yfinance](https://pypi.org/project/yfinance)). | Yes: each user fetches for their own personal use. It can break or be blocked at any time. | **No**: serving Yahoo data to third parties is redistribution | **No**: explicitly prohibited |
| **Damodaran data sets** (NYU Stern) | Equity risk premium, industry betas, industry margins and multiples | Published free on [Damodaran Online](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datacurrent.html). No explicit licence was found, so credit and link the source, and do not redistribute the raw files. Mosa downloads them locally with `scripts/fetch_damodaran.py` and never commits them. | Yes | Cite and link; do not bundle raw files | Ask permission first |

## Rules that follow
- **Attribution in the UI:** the footer on every page credits SEC EDGAR, the Federal Reserve (H.15 via FRED), Yahoo Finance (personal use) and Damodaran.
- **No Yahoo data in anything we host,** including a free demo. A hosted build needs a display-licensed price provider behind a provider interface (#27), plus a manual price override. A public demo should run in fixtures mode (`VITE_USE_FIXTURES=1`) with a small, dated and labelled snapshot.
- **Do not commit fetched data:** `data/` is gitignored, and that covers caches, Damodaran files and the universe table.
- **SEC identity:** `SEC_USER_AGENT` comes from the environment or a gitignored `.env` (ADR 017).
- **Not used:** sites whose terms forbid building tools or datasets from them (for example Macrotrends).

See also [sources.md](sources.md) for coverage and gaps, and ADRs 012 and 017 in [decisions](../architecture/decisions.md).
