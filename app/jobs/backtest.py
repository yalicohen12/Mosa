"""Point-in-time backtest of the default assumptions (issue #2; method in docs/validation/backtest-method.md).

    python -m app.jobs.backtest                       # top 200 US filers by 2013 revenue, as-of 2014-12-31 .. 2020-12-31
    python -m app.jobs.backtest --top 50 --limit 10   # quick run
    python -m app.jobs.backtest --report-only         # rebuild the report from the last CSV

Needs SEC_USER_AGENT. Uses the SEC universe table (python -m app.jobs.universe) to pick the sample, the shared EDGAR
limiter for companyfacts, yfinance for daily prices (cached under DATA_DIR/backtest/prices), FRED DGS10 history and
DATA_DIR/damodaran/erp_history.csv (scripts/fetch_damodaran.py --history). Writes docs/validation/backtest-<date>.{csv,md}.
"""
import argparse
import csv
import io
import logging
import re
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

from app import config
from app.backtest import metrics
from app.backtest.pit import DELIST_GAP_DAYS, DELIST_RETURN, PriceSeries
from app.backtest.runner import CompanyData, MarketData, Skip, evaluate
from app.data import edgar
from app.data.errors import DataError
from app.universe import baserates
from app.universe.repository import UniverseRepository

log = logging.getLogger(__name__)
FRED_HISTORY = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
SELECTION_YEAR = 2013
ASOF = [date(y, 12, 31) for y in range(2014, 2021)]
HORIZONS = (1, 3, 5)
FINANCIAL_SIC = (6000, 6799)
OUT = Path(__file__).resolve().parents[2] / "docs" / "validation"


def _dir() -> Path:
    d = config.DATA_DIR / "backtest"
    (d / "prices").mkdir(parents=True, exist_ok=True)
    return d


def _stale(p: Path, max_age_days: int | None) -> bool:
    return not p.exists() or (max_age_days is not None and time.time() - p.stat().st_mtime > max_age_days * 86400)


def load_prices(ticker: str, max_age_days: int | None = None) -> PriceSeries | None:
    """Daily bars since 2008 from yfinance, cached as CSV (date, close, adj_close, split); re-downloaded when older than `max_age_days`."""
    p = _dir() / "prices" / f"{ticker}.csv"
    if _stale(p, max_age_days):
        import yfinance as yf

        from app.data import yahoo
        df = yahoo.call(lambda: yf.Ticker(ticker).history(start="2008-01-01", auto_adjust=False, actions=True))
        if df is None or df.empty:
            p.write_text("date,close,adj_close,split\n")
            return None
        with p.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["date", "close", "adj_close", "split"])
            for i, r in df.iterrows():
                if r["Close"] == r["Close"] and r["Adj Close"] == r["Adj Close"]:
                    w.writerow([i.date().isoformat(), r["Close"], r["Adj Close"], r.get("Stock Splits", 0) or 0])
    rows = list(csv.DictReader(p.open()))
    if not rows:
        return None
    return PriceSeries(dates=[date.fromisoformat(r["date"]) for r in rows], close=[float(r["close"]) for r in rows],
                       adj_close=[float(r["adj_close"]) for r in rows],
                       splits=[(date.fromisoformat(r["date"]), float(r["split"])) for r in rows if float(r["split"] or 0) > 0])


def load_rf(max_age_days: int | None = None) -> list[tuple[date, float]]:
    p = _dir() / "dgs10.csv"
    if _stale(p, max_age_days):
        r = httpx.get(FRED_HISTORY, timeout=60, follow_redirects=True)
        r.raise_for_status()
        p.write_text(r.text)
    out = []
    for row in list(csv.reader(io.StringIO(p.read_text())))[1:]:
        if len(row) >= 2 and row[1].strip() not in ("", "."):
            out.append((date.fromisoformat(row[0]), float(row[1]) / 100))
    return out


def load_erp() -> list[tuple[date, float]]:
    p = config.DATA_DIR / "damodaran" / "erp_history.csv"
    if not p.exists():
        log.warning("no %s; every date uses the 4.5%% fallback ERP", p)
        return []
    return sorted((date(int(r["year"]), 1, 1), float(r["erp"])) for r in csv.DictReader(p.open()))


def select_sample(top: int) -> tuple[list[tuple[int, str, int | None, float]], list[dict]]:
    """Largest US filers by SELECTION_YEAR revenue (known before the first as-of date), financials excluded.
    Returns ([(cik, ticker, sic, revenue)], dropped) where dropped lists companies with no current ticker (survivorship)."""
    repo = UniverseRepository()
    panel = baserates.panel(repo.facts("US", baserates.TAGS))
    ranked = sorted(((e, ys[SELECTION_YEAR]["revenue"]) for e, ys in panel.items()
                     if SELECTION_YEAR in ys and ys[SELECTION_YEAR].get("revenue")), key=lambda x: -x[1])
    sics = repo.sic_codes("US")
    tickers = edgar.tickers_by_cik()
    picked, dropped = [], []
    for entity, rev in ranked:
        if len(picked) >= top:
            break
        cik = int(entity)
        sic = sics.get(entity)
        if sic is None:
            try:
                s = edgar.fetch_submissions(cik).get("sic")
                sic = int(s) if s else None
            except DataError:
                sic = None
        if sic is not None and FINANCIAL_SIC[0] <= sic <= FINANCIAL_SIC[1]:
            continue
        t = tickers.get(cik)
        if t is None:
            dropped.append({"cik": cik, "revenue": rev, "reason": "no current ticker (acquired, delisted or re-registered)"})
            continue
        picked.append((cik, t, sic, rev))
    return picked, dropped


def run(top: int, limit: int | None, mc_n: int) -> tuple[list[dict], list[dict], list[dict]]:
    market = MarketData(index=load_prices("SPY"), rf=load_rf(), erp=load_erp())
    sample, dropped = select_sample(top)
    if limit:
        sample = sample[:limit]
    rows, skips = [], []
    for i, (cik, t, sic, _rev) in enumerate(sample, 1):
        log.info("[%d/%d] %s", i, len(sample), t)
        try:
            facts = edgar.fetch_companyfacts(cik, ttl=timedelta(days=30))
        except DataError as e:
            skips.append({"ticker": t, "asof": "*", "reason": f"companyfacts: {e}"})
            continue
        px = load_prices(t)
        if px is None:
            skips.append({"ticker": t, "asof": "*", "reason": "no price history"})
            continue
        c = CompanyData(ticker=t, cik=cik, sic=sic, facts=facts, prices=px)
        for d in ASOF:
            try:
                rows.append(evaluate(c, market, d, horizons=HORIZONS, mc_n=mc_n))
            except Skip as e:
                skips.append({"ticker": t, "asof": d.isoformat(), "reason": str(e)})
            except Exception as e:  # a batch run must finish: record engine/normalizer errors as findings, with the trace in the log
                log.exception("%s %s failed", t, d)
                skips.append({"ticker": t, "asof": d.isoformat(), "reason": f"error: {type(e).__name__}: {e}"[:200]})
    return rows, skips, dropped


def _f(x: float | None, pct: bool = False, nd: int = 2) -> str:
    if x is None:
        return "–"
    return f"{x:.1%}" if pct else f"{x:.{nd}f}"


def to_obs(rows: list[dict]) -> list[metrics.Obs]:
    return [metrics.Obs(ticker=r["ticker"], asof=r["asof"], group=r["sector"], ratio=float(r["ratio_base"]),
                        prob=None if r["prob_above_price"] in (None, "") else float(r["prob_above_price"]),
                        excess={h: None if r.get(f"excess_{h}y") in (None, "") else float(r[f"excess_{h}y"]) for h in HORIZONS})
            for r in rows if r["ratio_base"] not in (None, "") and float(r["ratio_base"]) > 0]


def report(rows: list[dict], skips: list[dict], dropped: list[dict], stamp: str) -> str:
    obs = to_obs(rows)
    neg = sum(1 for r in rows if float(r["ratio_base"]) <= 0)
    med = metrics.ratio_summary(obs, "asof")
    pooled = sorted(o.ratio for o in obs)
    overall = pooled[len(pooled) // 2] if pooled else None
    L = [f"# Point-in-time backtest of the default assumptions ({stamp})", "",
         "Method: [backtest-method.md](backtest-method.md). Generated by `python -m app.jobs.backtest`; edit only the Findings section.", "",
         "## Sample",
         f"- {len({r['ticker'] for r in rows})} companies, {len(rows)} observations (company x as-of date), as-of "
         f"{ASOF[0]} .. {ASOF[-1]} (year-ends); horizons {', '.join(f'{h}y' for h in HORIZONS)}.",
         f"- Selection: largest US filers by {SELECTION_YEAR} revenue (SEC frames), financials (SIC 6000-6799) excluded.",
         f"- Dropped before valuation (survivorship): {len(dropped)} large {SELECTION_YEAR} filers have no current ticker.",
         f"- Skipped observations: {len(skips)}; negative or zero base value: {neg} (excluded from ratio statistics).", "",
         "## Forward returns: coverage", "",
         f"A series whose last bar is over {DELIST_GAP_DAYS} days before the newest bar is treated as delisted and takes a terminal return of "
         f"{DELIST_RETURN:.0%} from its last close (assumption, `pit.DELIST_RETURN`). Names with no current ticker never reach this step (see the dropped count above).", "",
         "| horizon | normal | terminal (delisted) | missing (excluded) |", "|---|---|---|---|"]
    L += [f"| {h}y | {c['ok']} | {c['delisted']} | {c['missing']} |" for h, c in metrics.return_status(rows, HORIZONS).items()]
    L += ["", "## Level: base value / price", "",
         f"Pooled median: **{_f(overall)}** (issue #2 decision rule: defaults v2 if outside 0.8-1.25).", "",
         "| as-of | n | p25 | median | p75 |", "|---|---|---|---|---|"]
    L += [f"| {r['asof']} | {r['n']} | {_f(r['p25'])} | {_f(r['median'])} | {_f(r['p75'])} |" for r in sorted(med, key=lambda r: r["asof"])]
    L += ["", "| sector | n | p25 | median | p75 |", "|---|---|---|---|---|"]
    L += [f"| {r['group']} | {r['n']} | {_f(r['p25'])} | {_f(r['median'])} | {_f(r['p75'])} |" for r in metrics.ratio_summary(obs)]
    L += ["", "## Ranking: does cheap-by-the-model beat the market?", "",
          "Spearman rank correlation of log(value/price) with forward total return minus SPY total return. "
          "Mean of per-date ICs (t-stat across dates) and pooled.", "",
          "| horizon | n | mean IC | t | dates | pooled IC |", "|---|---|---|---|---|---|"]
    for h in HORIZONS:
        ic = metrics.rank_ic(obs, h)
        L.append(f"| {h}y | {ic['n']} | {_f(ic['mean_ic'], nd=3)} | {_f(ic['t_stat'])} | {ic['dates']} | {_f(ic['pooled_ic'], nd=3)} |")
    for h in HORIZONS:
        L += ["", f"Quintiles by value/price, {h}y excess return (1 = most expensive by the model, 5 = cheapest):", "",
              "| quintile | n | mean excess | median excess |", "|---|---|---|---|"]
        L += [f"| {q['bucket']} | {q['n']} | {_f(q['mean_excess'], True)} | {_f(q['median_excess'], True)} |" for q in metrics.quintiles(obs, h)]
    L += ["", "## Calibration: Monte Carlo P(value > price) vs beating the market", "",
          "Outcome = forward total return above SPY's. Skill = 1 - Brier / Brier of always forecasting the base rate (> 0 adds information)."]
    for h in HORIZONS:
        c = metrics.calibration(obs, h)
        L += ["", f"**{h}y**: n {c['n']}, base rate {_f(c['base_rate'], True)}, Brier {_f(c['brier'], nd=3)}, "
              f"reference {_f(c['brier_ref'], nd=3)}, skill {_f(c['skill'], nd=3)}", "",
              "| P bin | n | mean P | hit rate |", "|---|---|---|---|"]
        L += [f"| {b['lo']:.1f}-{b['hi']:.1f} | {b['n']} | {_f(b['mean_prob'], True)} | {_f(b['hit_rate'], True)} |" for b in c["bins"]]
    band = [r for r in rows if r.get("in_band_3y") not in (None, "")]
    if band:
        hits = sum(1 for r in band if str(r["in_band_3y"]) in ("True", "1"))
        L += ["", f"Price 3 years later inside the bear-bull band: {hits}/{len(band)} ({hits / len(band):.0%})."]
    reasons: dict[str, int] = {}
    for s in skips:
        msg = s["reason"].removeprefix(f"{s['ticker']}: ")  # engine messages start with the ticker
        k = re.sub(r"\d{4}-\d{2}-\d{2}", "<date>", msg)[:70]
        reasons[k] = reasons.get(k, 0) + 1
    L += ["", "## Skips", "", "| reason | count |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(reasons.items(), key=lambda x: -x[1])]
    L += ["", "## Findings", "", "_Written by hand after each run._", ""]
    return "\n".join(L)


def _write(rows: list[dict], skips: list[dict], dropped: list[dict], stamp: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    csv_p, md_p = OUT / f"backtest-{stamp}.csv", OUT / f"backtest-{stamp}.md"
    if rows:
        with csv_p.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    with (OUT / f"backtest-{stamp}-skips.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["ticker", "asof", "reason"])
        w.writeheader()
        w.writerows(skips + [{"ticker": f"CIK {d['cik']}", "asof": "-", "reason": d["reason"]} for d in dropped])
    text = report(rows, skips, dropped, stamp)
    if md_p.exists() and "## Findings" in md_p.read_text():  # keep hand-written findings across reruns
        old = md_p.read_text().split("## Findings", 1)[1]
        text = text.split("## Findings", 1)[0] + "## Findings" + old
    md_p.write_text(text)
    return md_p


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.jobs.backtest", description="Point-in-time backtest of the default assumptions.")
    ap.add_argument("--top", type=int, default=200, help="candidates by revenue before exclusions (default 200)")
    ap.add_argument("--limit", type=int, help="value only the first N selected companies")
    ap.add_argument("--mc", type=int, default=2000, help="Monte Carlo draws per observation (default 2000)")
    ap.add_argument("--date", default=date.today().isoformat(), help="report date stamp")
    ap.add_argument("--report-only", action="store_true", help="rebuild the markdown from an existing CSV")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.report_only:
        rows = list(csv.DictReader((OUT / f"backtest-{args.date}.csv").open()))
        sk = list(csv.DictReader((OUT / f"backtest-{args.date}-skips.csv").open()))
        skips = [s for s in sk if not s["ticker"].startswith("CIK ")]
        dropped = [{"cik": s["ticker"][4:], "revenue": 0, "reason": s["reason"]} for s in sk if s["ticker"].startswith("CIK ")]
        print(_write(rows, skips, dropped, args.date))
        return 0
    rows, skips, dropped = run(args.top, args.limit, args.mc)
    print(_write(rows, skips, dropped, args.date), f"{len(rows)} observations, {len(skips)} skips, {len(dropped)} dropped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
