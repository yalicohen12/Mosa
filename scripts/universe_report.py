"""Universe validation harness: run routes._build over tests/universe/tickers.csv and report FAILURE MODES.

Market price is only a rough sanity anchor here, never a target (see docs/validation/README.md).
Usage: python scripts/universe_report.py [--limit N] [--out-dir docs/validation] [--date YYYY-MM-DD]
"""
import argparse
import csv
import math
import statistics
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ["ticker", "sector", "industry", "model", "status", "price", "bear", "base", "bull", "blended", "base_over_price", "tv_share",
          "profitable", "warnings", "critical_flags", "reliability", "dq_top", "error", "pit_over_live"]
BAND = (0.6, 1.6)
LN3 = math.log(3)


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def run_one(ticker: str, history: bool = False) -> dict:
    """Never raises: failures become model='error' with the exception class/message."""
    from app.container import get_container
    from app.core.errors import RateLimited
    from app.data.errors import TickerNotFound
    from app.engine import residual_income as ri_eng
    from app.engine.dcf import value
    from app.engine.schemas import Assumptions
    r = dict.fromkeys(FIELDS, "")
    r["ticker"] = ticker
    try:
        while True:  # the service caps how fast cold companies open (#36); wait it out rather than fail the row
            try:
                c = get_container().companies.get(ticker)
                break
            except RateLimited as e:
                time.sleep(e.retry_after + 0.1)
        p = c.payload
        r.update(sector=p.get("sector") or "", industry=p.get("industry") or "", status=p.get("status", ""), price=p.get("price") or "")
        if p.get("status") != "ready":
            r["model"] = "unsupported"
            r["error"] = p.get("reason", "")
            return r
        r["model"] = "ri" if p.get("model") == "ri" else "fcff"
        sv = p["scenario_values"]
        for k in ("bear", "base", "bull", "blended"):
            r[k] = sv[k]
        if _num(r["price"]) and _num(r["base"]) and r["price"] > 0 and r["base"] > 0:
            r["base_over_price"] = r["base"] / r["price"]
        da = p["default_assumptions"]
        if r["model"] == "ri":
            res = ri_eng.ri_value(c.base, ri_eng.RIAssumptions(**da["base"]), reverse=False)
            last = (p.get("history") or [{}])[-1]
            r["profitable"] = int((last.get("roe") or 0) > 0)
            r["tv_share"] = res.tv_share if res.tv_share is not None else ""
        else:
            res = value(c.base, Assumptions(**da["base"]), reverse=False)
            last = (p.get("history") or [{}])[-1]
            r["profitable"] = int((last.get("ebit_margin") or 0) > 0)
            r["tv_share"] = res.terminal.tv_share_of_ev if res.terminal.tv_share_of_ev is not None else ""
        r["reliability"] = (p.get("reliability") or {}).get("level", "")
        if history and r["model"] == "fcff" and _num(r["blended"]) and r["blended"] > 0:
            # the point-in-time path has no market cap to correct share counts with, so it can disagree with the live value (Visa, 2026-11-28)
            pts = get_container().history.get(ticker).points
            if pts:
                r["pit_over_live"] = pts[-1].blended / r["blended"]
        dq = p.get("data_quality", [])
        r["warnings"] = len(res.warnings)
        r["critical_flags"] = sum(d["severity"] == "critical" for d in dq)
        top = sorted(dq, key=lambda d: d["severity"] != "critical")[:3]
        r["dq_top"] = " | ".join(f"{d['severity']}:{d['msg']}"[:90] for d in top)
    except TickerNotFound as e:  # unknown/delisted ticker: a clean 404, not a crash
        r["model"], r["status"], r["error"] = "not_found", "not_found", f"TickerNotFound: {e.message}"
    except Exception as e:  # noqa: BLE001 - the harness must survive anything
        r["model"] = "error"
        r["status"] = "error"
        r["error"] = f"{type(e).__name__}: {e}"[:200]
    return r


# ---------------- summary (pure functions over rows; tested offline) ----------------
def _f(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _bad(x):
    return x is not None and not math.isfinite(x)


def quantiles(xs):
    xs = sorted(xs)
    if not xs:
        return None
    if len(xs) < 4:
        m = statistics.median(xs)
        return m, xs[0], xs[-1]
    q = statistics.quantiles(xs, n=4, method="inclusive")
    return q[1], q[0], q[2]


def dist(rows, key):
    out = {}
    for r in rows:
        if r["model"] in ("fcff", "ri") and _f(r.get("base_over_price")) is not None:
            out.setdefault(r.get(key) or "(none)", []).append(r["base_over_price"])
    res = {}
    for k, v in out.items():
        med, q1, q3 = quantiles(v)
        res[k] = {"n": len(v), "median": med, "iqr": (q1, q3), "biased": len(v) >= 3 and not BAND[0] <= med <= BAND[1]}
    return res


def summarize(rows) -> dict:
    valued = [r for r in rows if r["model"] in ("fcff", "ri")]
    nums = lambda r: [_f(r.get(k)) for k in ("bear", "base", "bull", "blended")]  # noqa: E731
    ratios = [(r["ticker"], r["base_over_price"]) for r in valued if _f(r.get("base_over_price"))]
    tv = [(r["ticker"], r["tv_share"]) for r in valued if _f(r.get("tv_share")) is not None]
    return {
        "n": len(rows), "n_valued": len(valued),
        "crashes": [(r["ticker"], r["error"]) for r in rows if r["model"] == "error"],
        "nan_inf": [r["ticker"] for r in valued if any(x is None or not math.isfinite(x) for x in nums(r))],
        "not_found": [r["ticker"] for r in rows if r["model"] == "not_found"],
        "unsupported": [r["ticker"] for r in rows if r["model"] == "unsupported"],
        "neg_base_profitable": [(r["ticker"], r["base"]) for r in valued if _f(r.get("base")) is not None and r["base"] <= 0 and str(r.get("profitable")) == "1"],
        "neg_base_all": [r["ticker"] for r in valued if _f(r.get("base")) is not None and r["base"] <= 0],
        "outliers": sorted([(t, x) for t, x in ratios if abs(math.log(x)) > LN3], key=lambda z: z[1]),
        "order_violations": [r["ticker"] for r in valued if all(x is not None and math.isfinite(x) for x in nums(r)[:3])
                             and not nums(r)[0] <= nums(r)[1] <= nums(r)[2]],
        "pit_mismatch": sorted([(r["ticker"], r["pit_over_live"]) for r in valued if _f(r.get("pit_over_live")) and not 0.5 <= r["pit_over_live"] <= 2], key=lambda z: z[1]),
        "unusable": [r["ticker"] for r in valued if r.get("reliability") == "unusable"],
        "low": [r["ticker"] for r in valued if r.get("reliability") == "low"],
        "by_sector": dist(rows, "sector"), "by_model": dist(rows, "model"),
        "critical_share": (sum(1 for r in valued if int(r.get("critical_flags") or 0) > 0) / len(valued)) if valued else 0.0,
        "critical_tickers": [r["ticker"] for r in valued if int(r.get("critical_flags") or 0) > 0],
        "tv_high": sorted([(t, x) for t, x in tv if x > 0.9], key=lambda z: -z[1]),
        "tv_low": sorted([(t, x) for t, x in tv if x < 0.3], key=lambda z: z[1]),
        "overall": quantiles([x for _, x in ratios]),
    }


def _fmt_dist(d):
    lines = ["| group | n | median | IQR | flag |", "|---|---|---|---|---|"]
    for k, v in sorted(d.items(), key=lambda kv: kv[1]["median"]):
        lines.append(f"| {k} | {v['n']} | {v['median']:.2f} | {v['iqr'][0]:.2f} - {v['iqr'][1]:.2f} | {'BIASED' if v['biased'] else ''} |")
    return "\n".join(lines)


def render_md(s: dict, day: str, findings: str = "") -> str:
    L = [f"# Universe validation {day}", "",
         "Generated by `scripts/universe_report.py`. This report measures **failure modes**, not price-matching. The market price is only a rough "
         "sanity anchor (a systematic sector-level gap points at a rule problem; a single-ticker gap does not).", "",
         f"Universe: {s['n']} tickers, {s['n_valued']} valued, {len(s['unsupported'])} unsupported, {len(s['not_found'])} not found, {len(s['crashes'])} crashes.", "",
         "## Failure modes", "",
         f"- Crashes: {len(s['crashes'])}" + "".join(f"\n  - {t}: {e}" for t, e in s["crashes"]),
         f"- NaN / inf / missing scenario value: {len(s['nan_inf'])} {s['nan_inf']}",
         f"- Unsupported by design (REIT, insurer, foreign filer, no US-GAAP data; a clean `status: unsupported`, not a crash): {len(s['unsupported'])} {s['unsupported']}",
         f"- Ticker not found (delisted/renamed; clean 404): {len(s['not_found'])} {s['not_found']}",
         f"- Reliability unusable: {len(s['unusable'])} {s['unusable']}; low: {len(s['low'])} {s['low']}",
         f"- Negative base, profitable company: {len(s['neg_base_profitable'])} {[(t, round(b, 1)) for t, b in s['neg_base_profitable']]}",
         f"- Negative base, any company: {len(s['neg_base_all'])} {s['neg_base_all']}",
         f"- Ordering violations (bear <= base <= bull): {len(s['order_violations'])} {s['order_violations']}",
         f"- |log(base/price)| > ln 3 outliers: {len(s['outliers'])}",
         ] + [f"  - {t}: {x:.2f}x" for t, x in s["outliers"]] + [
         f"- History vs live value mismatch (latest history point / live blended outside 0.5-2; only with --history): {[(t, round(x, 2)) for t, x in s['pit_mismatch']]}",
         f"- Tickers with a critical data_quality flag: {s['critical_share']:.0%} ({len(s['critical_tickers'])}): {s['critical_tickers']}",
         f"- Terminal-value share > 90%: {[(t, round(x, 2)) for t, x in s['tv_high']]}",
         f"- Terminal-value share < 30%: {[(t, round(x, 2)) for t, x in s['tv_low']]}", "",
         f"## base/price distribution (positive bases only; BIASED = median outside [{BAND[0]}, {BAND[1]}], n >= 3)", ""]
    if s["overall"]:
        L.append(f"Overall median {s['overall'][0]:.2f}, IQR {s['overall'][1]:.2f} - {s['overall'][2]:.2f}.\n")
    L += ["### By model", "", _fmt_dist(s["by_model"]), "", "### By sector", "", _fmt_dist(s["by_sector"]), ""]
    if findings:
        L += [findings]
    return "\n".join(L)


FINDINGS_MARK = "## Findings"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out-dir", default=str(ROOT / "docs" / "validation"))
    ap.add_argument("--history", action="store_true", help="also compare the latest value-history point with the live value (slower)")
    ap.add_argument("--date", default=date.today().isoformat())
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    tickers = [r["ticker"] for r in csv.DictReader(open(ROOT / "tests" / "universe" / "tickers.csv"))][: a.limit]
    rows = []
    # ponytail: sequential; app/data/edgar.py already spaces requests globally (<= ~8 req/s) and the sqlite cache is shared
    for i, t in enumerate(tickers, 1):
        t0 = time.time()
        rows.append(run_one(t, a.history))
        print(f"[{i}/{len(tickers)}] {t} {rows[-1]['model']} {rows[-1]['base_over_price']} {rows[-1]['error'][:60]} ({time.time() - t0:.1f}s)", flush=True)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"universe-{a.date}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4g}" if isinstance(v, float) else v) for k, v in r.items()})
    md = out / f"universe-{a.date}.md"
    old = md.read_text() if md.exists() else ""
    keep = old[old.index(FINDINGS_MARK):] if FINDINGS_MARK in old else ""  # hand-written findings survive a rerun
    md.write_text(render_md(summarize(rows), a.date, keep))


if __name__ == "__main__":
    main()
