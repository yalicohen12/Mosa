"""Personal calibration (#116): how good were your probabilities and your Monte Carlo bands? Pure functions.

- Brier score = mean((p - outcome)^2) over resolved theses: 0 is perfect, 0.25 is what always saying 50% scores.
- Calibration curve: theses bucketed by stated probability (0-20%, ..., 80-100%), each bucket's stated mean vs the
  share that came true. A well-calibrated journal lies on the diagonal.
- Band hit rate: share of reviews where the split-adjusted price landed inside the entry's Monte Carlo P10-P90 band;
  80% is what a calibrated band delivers. Well below that (under 65%) means the bands were too narrow.
"""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel

MIN_RESOLVED = 5      # no report on fewer resolved entries: a Brier score on 2 guesses says nothing
BAND_EXPECTED = 0.80
BAND_WIDEN_BELOW = 0.65
BINS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0000001)


class CalibrationBin(BaseModel):
    lo: float
    hi: float
    n: int
    stated: float | None    # mean stated probability in the bin
    realised: float | None  # share of theses in the bin that held


class CalibrationReport(BaseModel):
    resolved: int
    needed: int = MIN_RESOLVED
    ready: bool
    brier: float | None
    brier_baseline: float = 0.25  # always answering 50%
    bins: list[CalibrationBin]
    band_reviews: int
    band_hit_rate: float | None
    band_expected: float = BAND_EXPECTED
    widen_bands: bool
    message: str


def brier(pairs: list[tuple[float, bool]]) -> float | None:
    return sum((p - float(o)) ** 2 for p, o in pairs) / len(pairs) if pairs else None


def bins(pairs: list[tuple[float, bool]]) -> list[CalibrationBin]:
    out = []
    for lo, hi in zip(BINS[:-1], BINS[1:], strict=True):
        inb = [(p, o) for p, o in pairs if lo <= p < hi]
        out.append(CalibrationBin(lo=lo, hi=min(hi, 1.0), n=len(inb),
                                  stated=sum(p for p, _ in inb) / len(inb) if inb else None,
                                  realised=sum(1.0 for _, o in inb if o) / len(inb) if inb else None))
    return out


def report(pairs: list[tuple[float, bool]], band_hits: list[bool]) -> CalibrationReport:
    n = len(pairs)
    ready = n >= MIN_RESOLVED
    b = brier(pairs) if ready else None
    nb = len(band_hits)
    rate = sum(1 for h in band_hits if h) / nb if nb >= MIN_RESOLVED else None
    widen = rate is not None and rate < BAND_WIDEN_BELOW
    if not ready:
        msg = f"Resolve {MIN_RESOLVED - n} more {'thesis' if MIN_RESOLVED - n == 1 else 'theses'} to see your calibration."
    else:
        verdict = "better than" if b is not None and b < 0.25 else "no better than"
        msg = f"Brier score {b:.3f} over {n} resolved theses: {verdict} always saying 50% (0.250)."
    if widen and rate is not None:
        msg += (f" The price landed inside your P10-P90 band {rate:.0%} of the time against the 80% a calibrated band delivers:"
                " widen the Monte Carlo ranges (larger standard deviations).")
    return CalibrationReport(resolved=n, ready=ready, brier=b, bins=bins(pairs) if ready else [], band_reviews=nb,
                             band_hit_rate=rate, widen_bands=widen, message=msg)


def split_factor(splits: list[tuple[date, float]], start: date, end: date) -> float:
    """Shares per original share from splits after `start` up to `end` (a 4:1 split gives 4)."""
    f = 1.0
    for d, ratio in splits:
        if start < d <= end and ratio > 0:
            f *= ratio
    return f


def band_hit(p10: float, p90: float, price_entry_basis: float) -> bool:
    return p10 <= price_entry_basis <= p90
