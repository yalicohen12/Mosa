"""Peer service (ADR 019): which companies a ticker is compared with, and their multiples.

Default peers are Yahoo's same-industry/sector names, scored with OUR pipeline (EDGAR fundamentals + cached prices) so
multiples match the subject's definitions, filtered to large/mid caps and ranked by size. A user override (stored by
PeerOverrideRepository) replaces the default set and skips the size filter."""
import math
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from app.core.errors import InvalidInput
from app.data.errors import DataError
from app.engine import relative
from app.engine.inputs import base_from_fundamentals, ttm_metrics
from app.engine.ri_defaults import ri_base_from_financials
from app.repositories.market_data import MarketData
from app.repositories.peers import PeerOverrideRepository

MAX_PEERS = 8
MAX_OVERRIDE = 15
MIN_MCAP = 2e9  # USD; "large/mid cap". ponytail: single threshold, no US-listing check beyond "has EDGAR 10-K data"
ROW_TTL = 3600
_TICKER = re.compile(r"[A-Z0-9.\-]{1,10}")
PeerRow = dict  # {ticker, name, price, market_cap ($M), multiples, flags}


@dataclass(frozen=True)
class Resolved:
    source: str  # default | custom
    rows: list[PeerRow]
    skipped: list[dict[str, str]]


class PeerService:
    def __init__(self, market: MarketData, overrides: PeerOverrideRepository, clock: Callable[[], float] = time.time):
        self.market = market
        self.overrides = overrides
        self._clock = clock
        self._rows: dict[str, tuple[float, PeerRow, str]] = {}
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._rows.clear()

    # ---- overrides

    def get_override(self, ticker: str) -> list[str] | None:
        return self.overrides.get(ticker)

    def set_override(self, ticker: str, tickers: list[str] | None) -> list[str] | None:
        """Normalise (upper, dedupe, drop self, cap at 15) and store; None/empty resets to the default set."""
        t = ticker.upper()
        clean = list(dict.fromkeys(s.strip().upper() for s in (tickers or [])))
        for s in clean:
            if not _TICKER.fullmatch(s):
                raise InvalidInput(f"bad ticker {s!r}")
        clean = [s for s in clean if s != t][:MAX_OVERRIDE]
        self.overrides.set(t, clean or None)
        return clean or None

    # ---- scoring

    def company_row(self, ticker: str, model: str = "fcff") -> PeerRow:
        """Multiples for one company via our pipeline. Raises DataError/ValueError if unusable.
        model "fcff": EV/profit multiples; "residual_income": P/E, P/B, P/TBV. Peers of the other kind are rejected."""
        hit = self._rows.get(ticker)
        if hit and hit[2] == model and self._clock() - hit[0] < ROW_TTL:
            return hit[1]
        f = self.market.fundamentals(ticker)
        if f.sector_model != model:
            raise ValueError("not a financial: not comparable with P/E-P/B-P/TBV multiples" if model == "residual_income"
                             else "financial/REIT: not comparable with FCFF-model multiples")
        px = self.market.prices(ticker)
        if model == "residual_income":
            if f.financials is None:
                raise ValueError("no financials block")
            b = ri_base_from_financials(f.financials, px.last_price, px.splits, f.shares_outstanding)
            row = {"ticker": ticker, "name": f.name, "price": px.last_price, "market_cap": px.last_price * b.diluted_shares,
                   "multiples": relative.fin_multiples(relative.fin_metrics(f.financials, b), px.last_price), "flags": []}
        else:
            base = base_from_fundamentals(f, px.last_price, px.splits, px.market_cap)
            row = {"ticker": ticker, "name": f.name, "price": px.last_price, "market_cap": px.last_price * base.diluted_shares,  # $M
                   "multiples": relative.current_multiples(ttm_metrics(f), base, px.last_price),
                   "flags": [x.code for x in f.quality.flags if x.code == "da_partial" or x.code.startswith("ttm_da")]}  # EV/EBITDA caveats
        with self._lock:
            self._rows[ticker] = (self._clock(), row, model)
        return row

    def _try(self, ticker: str, min_mcap: float, model: str) -> tuple[PeerRow | None, str | None]:
        try:
            row = self.company_row(ticker, model)
            if row["market_cap"] * 1e6 < min_mcap:
                return None, f"market cap ${row['market_cap'] / 1e3:.1f}B below ${min_mcap / 1e9:.0f}B"
            return row, None
        except (DataError, ValueError) as e:
            return None, getattr(e, "message", None) or getattr(e, "code", None) or str(e)
        except Exception as e:  # one bad peer must never break the page
            return None, f"{type(e).__name__}: {e}"

    def resolve(self, ticker: str, model: str = "fcff") -> Resolved:
        """Default: the MAX_PEERS usable candidates closest in size; custom: all usable (no market-cap filter)."""
        ticker = ticker.upper()
        custom = self.get_override(ticker)
        cands = custom if custom else self.market.peer_candidates(ticker)[:MAX_PEERS * 3]
        with ThreadPoolExecutor(6) as ex:
            res = list(ex.map(lambda s: self._try(s, 0 if custom else MIN_MCAP, model), cands))
        usable = [(s, row) for s, (row, _) in zip(cands, res) if row]
        skipped = [{"ticker": s, "reason": why or ""} for s, (row, why) in zip(cands, res) if not row]
        if not custom:  # default: ranked by distance in log market cap to the target
            try:
                mc = self.company_row(ticker, model)["market_cap"]
                usable.sort(key=lambda sr: abs(math.log(sr[1]["market_cap"] / mc)))
            except (DataError, ValueError, ZeroDivisionError):
                pass  # no target market cap: keep Yahoo's weight order
            skipped += [{"ticker": s, "reason": "beyond peer limit (size-ranked)"} for s, _ in usable[MAX_PEERS:]]
            usable = usable[:MAX_PEERS]
        return Resolved("custom" if custom else "default", [r for _, r in usable], skipped)
