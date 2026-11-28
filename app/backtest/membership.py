"""Point-in-time S&P 500 membership from app/backtest/sp500_membership.csv (scripts/make_sp500_asof.py builds it).

A name is a member on d when added <= d < removed (blank removed = still in). The file starts at the 2016-12-31 snapshot, whose
members all carry added = 2016-12-31; they are treated as members from the beginning of time (the snapshot is the best
knowledge of who was in before), so a window that starts earlier than the snapshot is not empty. Pure; stdlib only.
"""
import csv
from bisect import bisect_right
from datetime import date
from pathlib import Path

FILE = Path(__file__).with_name("sp500_membership.csv")
SNAPSHOT = date(2016, 12, 31)
# membership ticker -> ticker that Yahoo/SEC use for the same company, for renames the file does not already apply. Empty
# until a survey finds one; add an entry only after checking that the series is the same company.
DATA_ALIAS: dict[str, str] = {}


class Membership:
    def __init__(self, rows: list[tuple[str, date, date | None]]):
        iv: dict[str, list[tuple[date, date]]] = {}
        self.joined: dict[str, date] = {}  # ticker -> first `added` as written (the snapshot date for 2016 members)
        for t, a, r in rows:
            self.joined[t] = min(a, self.joined.get(t, a))
            iv.setdefault(t, []).append((date.min if a <= SNAPSHOT else a, r or date.max))
        self._iv = {t: sorted(v) for t, v in iv.items()}
        self._starts = {t: [a for a, _ in v] for t, v in self._iv.items()}

    def is_member(self, ticker: str, d: date) -> bool:
        v = self._iv.get(ticker)
        if not v:
            return False
        i = bisect_right(self._starts[ticker], d) - 1
        return i >= 0 and d < v[i][1]

    def members_on(self, d: date) -> set[str]:
        return {t for t in self._iv if self.is_member(t, d)}

    def ever(self, start: date, end: date) -> list[str]:
        """Names that were a member on any day in [start, end], sorted."""
        return sorted(t for t, v in self._iv.items() if any(a <= end and r > start for a, r in v))

    def leaver(self, ticker: str) -> bool:
        return all(r != date.max for _, r in self._iv.get(ticker, []))


def load(path: Path = FILE) -> Membership:
    with open(path, newline="") as f:
        return Membership([(r["ticker"], date.fromisoformat(r["added"]), date.fromisoformat(r["removed"]) if r["removed"] else None)
                           for r in csv.DictReader(f)])
