"""Synthetic credit rating from interest coverage (Damodaran), used for the market cost of debt.

Pre-tax cost of debt = risk-free rate + the default spread of the rating that the company's interest coverage
(EBIT / interest expense) maps to. This is the rate the company would pay to borrow today; historical
interest / debt reflects old coupons and understates it for companies that borrowed cheaply or levered up.

Table: Damodaran, "Ratings, Interest Coverage Ratios and Default Spread", large non-financial firms,
data as of January 2026 (pages.stern.nyu.edu/~adamodar, datafile/ratings.html). Refresh each January
together with the ERP (scripts/fetch_damodaran.py). Mosa covers large and mid caps, so the large-firm table is used.
"""
from __future__ import annotations

SPREADS_AS_OF = "2026-01"

# (coverage lower bound, rating, default spread); coverage >= bound -> that rating. Ordered from highest coverage.
LARGE_FIRM_TABLE: tuple[tuple[float, str, float], ...] = (
    (8.50, "AAA", 0.0040),
    (6.50, "AA", 0.0055),
    (5.50, "A+", 0.0070),
    (4.25, "A", 0.0078),
    (3.00, "A-", 0.0089),
    (2.50, "BBB", 0.0111),
    (2.25, "BB+", 0.0138),
    (2.00, "BB", 0.0184),
    (1.75, "B+", 0.0275),
    (1.50, "B", 0.0321),
    (1.25, "B-", 0.0509),
    (0.80, "CCC", 0.0885),
    (0.65, "CC", 0.1261),
    (0.20, "C", 0.1600),
    (float("-inf"), "D", 0.1900),
)


def synthetic_rating(coverage: float) -> tuple[str, float]:
    """Interest coverage (EBIT / interest) -> (rating, default spread)."""
    for lo, rating, spread in LARGE_FIRM_TABLE:
        if coverage >= lo:
            return rating, spread
    return LARGE_FIRM_TABLE[-1][1], LARGE_FIRM_TABLE[-1][2]  # unreachable: last bound is -inf
