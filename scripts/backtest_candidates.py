"""Backtest candidate default rules against the shipped defaults (#17), judged by rank IC, not by the level.

    python scripts/backtest_candidates.py <candidate> <out_dir> [--limit N] [--mc N]

Candidates: baseline | growth_br | margin_br | both, each optionally suffixed _full (weight 1 instead of 0.5).
- growth_br: year-1 revenue growth blended with the median one-year growth of companies of the same size (and 2-digit
  SIC when that group has 30+ observations).
- margin_br: target EBIT margin blended with the median EBIT margin of the same group.
Base rates come from the SEC frames universe (DATA_DIR/cache.db) and use only observations whose end year is at least a
year before the as-of date, so no candidate sees the future. Results: docs/validation/backtest-defaults-candidates-*.md.
"""
import sys
from datetime import date
from pathlib import Path
from statistics import median

from app.backtest import runner
from app.engine.defaults import MacroInputs
from app.engine.fundamentals import Fundamentals
from app.engine.inputs import BaseInputs
from app.engine.schemas import Assumptions
from app.jobs import backtest as bt
from app.universe import baserates as br
from app.universe.repository import UniverseRepository

MIN_N = 30
SPAN = {"rev_cagr_1y": 1, "ebit_margin": 0}


def main(argv: list[str]) -> int:
    cand, out = argv[0], Path(argv[1])
    rest = argv[2:]
    limit = int(rest[rest.index("--limit") + 1]) if "--limit" in rest else None
    mc = int(rest[rest.index("--mc") + 1]) if "--mc" in rest else 300
    weight = 1.0 if cand.endswith("_full") else 0.5
    rule = cand.removesuffix("_full")

    repo = UniverseRepository()
    data = br.panel(repo.facts("US", br.TAGS))
    sic2_of = {e: s // 100 for e, s in repo.sic_codes("US").items()}
    obs = {m: br.observations(m, data) for m in SPAN}
    cache: dict[tuple[str, int, str | None, int | None], float | None] = {}

    def base_rate(metric: str, asof_year: int, revenue: float | None, sic: int | None) -> float | None:
        bucket = br.size_bucket(revenue) if revenue and revenue > 0 else None
        sic2 = sic // 100 if sic else None
        key = (metric, asof_year, bucket, sic2)
        if key not in cache:
            seen = [(e, r, v) for e, y, r, v in obs[metric] if y + SPAN[metric] <= asof_year - 1]
            cache[key] = None
            for want in ([sic2, None] if sic2 is not None else [None]):
                vals = [v for e, r, v in seen if (bucket is None or br.size_bucket(r) == bucket) and (want is None or sic2_of.get(e) == want)]
                if len(vals) >= MIN_N:
                    cache[key] = median(vals)
                    break
        return cache[key]

    current: dict[str, date] = {}
    derive, evaluate = runner.derive_assumptions, bt.evaluate

    def patched(f: Fundamentals, macro: MacroInputs, base: BaseInputs) -> tuple[Assumptions, dict[str, str], list[dict], tuple[float, float] | None]:
        a, prov, dq, anchors = derive(f, macro, base)
        if rule == "baseline":
            return a, prov, dq, anchors
        year, rev = current["asof"].year, (f.annual[-1].income.revenue if f.annual else None)
        upd: dict[str, float] = {}
        if rule in ("growth_br", "both") and (g := base_rate("rev_cagr_1y", year, rev, f.sic)) is not None:
            upd["revenue_growth_y1"] = (1 - weight) * a.revenue_growth_y1 + weight * g
        if rule in ("margin_br", "both") and (m := base_rate("ebit_margin", year, rev, f.sic)) is not None:
            upd["ebit_margin_target"] = (1 - weight) * a.ebit_margin_target + weight * m
        return (a.model_copy(update=upd) if upd else a), prov, dq, anchors

    def tracked(c: runner.CompanyData, m: runner.MarketData, asof: date, **kw: object) -> dict:
        current["asof"] = asof  # Fundamentals.as_of is the run time, not the backtest date
        return evaluate(c, m, asof, **kw)  # type: ignore[arg-type]

    runner.derive_assumptions = patched
    bt.evaluate = tracked
    bt.OUT = out
    out.mkdir(parents=True, exist_ok=True)
    rows, skips, dropped = bt.run(200, limit, mc)
    print(bt._write(rows, skips, dropped, cand), len(rows), "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
