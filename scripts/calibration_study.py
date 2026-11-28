"""Calibration of P(value > price) from point-in-time backtest CSVs (issue #25).

    uv run python scripts/calibration_study.py docs/validation/backtest-2026-11-21.csv [more.csv ...] [--out docs/research/calibration.md]

Each CSV is one run (written by `python -m app.jobs.backtest`, Monte Carlo seed 42). Rerun the backtest, then this, to refresh the
note: it rewrites <out> and one reliability SVG per CSV next to it. Stdlib plus app.backtest.metrics; no plotting dependency.
"""
import argparse
import csv
import re
from pathlib import Path

from app.backtest import metrics
from app.jobs.backtest import HORIZONS, to_obs

CAVEATS = """## Method

- Sample, point-in-time rules and seed: [backtest-method.md](../validation/backtest-method.md). At each as-of year-end the engine sees only filings and prices available then, runs the default Monte Carlo (2,000 draws, seed 42) and records P(value > price).
- Outcome: the stock's forward total return minus SPY's over 1, 3 and 5 years. "Beat SPY" = excess return > 0.
- Decile table: observations bucketed by P in fixed 0.1 steps. Because P piles up near 0 and 1, an equal-count version (each bucket holds a tenth of the observations) is given too.
- Reliability: mean P against the share that beat SPY, per bucket. A calibrated forecast lies on the dashed diagonal; dot area grows with bucket size.
- Brier = mean (P - outcome)^2. The reference forecasts the sample base rate every time; skill = 1 - Brier / reference, and below 0 means the probabilities are worse than ignoring the model.
- Observations overlap (the 3y and 5y windows of consecutive year-ends share years) and share market regimes, so effective sample sizes are far below n and no significance tests are given. Treat differences of a few points per bucket as noise.

## Caveats

- **Survivorship.** The universe is the largest 2013 filers that still have a current ticker. Companies that failed, were acquired or delisted are missing (the backtest note counts them). This flatters realised returns, most plausibly in the low-P buckets, where failures would have landed.
- **Look-ahead.** Fundamentals are cut by filing date and prices, risk-free rates and ERP by as-of date, but the universe and sector labels come from today's data, and beta and industry tables are today's vintages where history was not kept. The default assumptions, and the calibrated widths (ADR 023), were designed after seeing earlier runs of this same backtest, so those runs are in-sample for the design choices.
- **Single market, single window.** Year-ends 2014-2020 only, US large caps, financials excluded; this was a strong growth market, which penalises value-style "cheap" calls.
- **Defaults are being revised (issue #17).** This note describes the defaults as of each CSV. Rerun the script on the new CSV when it lands.
"""


def read(path: Path) -> list[metrics.Obs]:
    with path.open() as fh:
        return to_obs(list(csv.DictReader(fh)))


def svg(bins: dict[int, list[dict]], title: str) -> str:
    """Reliability diagram: x = mean forecast P, y = share that beat SPY, one line per horizon, dashed diagonal = perfect."""
    w = h = 400
    m = 50

    def px(v: float) -> float:
        return m + v * (w - 2 * m)

    def py(v: float) -> float:
        return h - m - v * (h - 2 * m)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h + 40}" font-family="sans-serif" font-size="12">',
           '<rect width="100%" height="100%" fill="white"/>',
           f'<text x="{w / 2}" y="20" text-anchor="middle" font-size="14">{title}</text>',
           f'<rect x="{m}" y="{m}" width="{w - 2 * m}" height="{h - 2 * m}" fill="none" stroke="#999"/>',
           f'<line x1="{px(0)}" y1="{py(0)}" x2="{px(1)}" y2="{py(1)}" stroke="#999" stroke-dasharray="4"/>']
    for t in (0, 0.25, 0.5, 0.75, 1):
        out += [f'<text x="{px(t)}" y="{h - m + 16}" text-anchor="middle">{t:.0%}</text>',
                f'<text x="{m - 6}" y="{py(t) + 4}" text-anchor="end">{t:.0%}</text>']
    out += [f'<text x="{w / 2}" y="{h - 10}" text-anchor="middle">forecast P(value &gt; price)</text>',
            f'<text x="12" y="{h / 2}" transform="rotate(-90 12 {h / 2})" text-anchor="middle">share that beat SPY</text>']
    for i, ((hz, rows), color) in enumerate(zip(bins.items(), ("#1f77b4", "#d62728", "#2ca02c"))):
        pts = " ".join(f"{px(r['mean_prob']):.1f},{py(r['hit_rate']):.1f}" for r in rows)
        out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>')
        out += [f'<circle cx="{px(r["mean_prob"]):.1f}" cy="{py(r["hit_rate"]):.1f}" r="{2 + min(r["n"], 400) ** 0.5 / 5:.1f}" fill="{color}"/>' for r in rows]
        out.append(f'<text x="{m + 10 + i * 60}" y="{h + 25}" fill="{color}">{hz}y</text>')
    return "\n".join([*out, "</svg>"])


def pct(x: float) -> str:
    return f"{x:.1%}"


def section(path: Path, out_dir: Path) -> str:
    obs = read(path)
    name = path.stem
    cal = {hz: metrics.calibration(obs, hz, tuple(i / 10 for i in range(11))) for hz in HORIZONS}
    (out_dir / f"calibration-{name}.svg").write_text(svg({hz: c["bins"] for hz, c in cal.items()}, f"Reliability: {name}"))
    lines = [f"## Run: `{name}`", "", f"![reliability diagram](calibration-{name}.svg)", "",
             "| horizon | n | base rate (beat SPY) | Brier | Brier of base rate | skill |", "|---|---|---|---|---|---|"]
    lines += [f"| {hz}y | {c['n']} | {pct(c['base_rate'])} | {c['brier']:.3f} | {c['brier_ref']:.3f} | {c['skill']:+.2f} |"
              for hz, c in cal.items() if c["n"]]
    for equal_count in (False, True):
        lines += ["", f"### Deciles of P ({'equal count' if equal_count else 'fixed 0.1 width'})", ""]
        for hz in HORIZONS:
            lines += [f"**{hz}y**", "", "| decile | P range | n | mean P | hit rate | mean excess | median excess |", "|---|---|---|---|---|---|---|"]
            lines += [f"| {r['decile']} | {r['lo']:.2f}-{r['hi']:.2f} | {r['n']} | {pct(r['mean_prob'])} | {pct(r['hit_rate'])} | "
                      f"{pct(r['mean_excess'])} | {pct(r['median_excess'])} |" for r in metrics.prob_deciles(obs, hz, equal_count)]
            lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("docs/research/calibration.md"))
    a = ap.parse_args(argv)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    body = "\n\n".join(section(p, a.out.parent) for p in a.csv)
    findings = "## Findings\n\n(write after running)"
    if a.out.exists() and (m := re.search(r"## Findings\n.*?(?=\n## Method)", a.out.read_text(), re.S)):
        findings = m.group(0).rstrip()  # hand-written; kept across reruns
    a.out.write_text("# Calibration of P(value > price)\n\nGenerated by `scripts/calibration_study.py`; only the Findings section is "
                     "hand-written and survives reruns.\n\n" + findings + "\n\n" + CAVEATS + "\n" + body + "\n")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
