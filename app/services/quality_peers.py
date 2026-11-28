"""Quality-score percentiles among industry peers (#105, ADR 019). No FastAPI, no SQL.

The universe cross-section (Piotroski F and Altman Z'' for every US operating filer's latest year) is built once per
universe version and kept in memory, like the base rates. A company's own scores come from the same engine formulas
on its 10-K periods; Altman is placed on the Z'' scale for everyone, because the market-value Z cannot be computed
across the universe."""
import threading
from dataclasses import dataclass

from app.core.errors import CompanyUnsupported
from app.engine.quality import altman, piotroski
from app.services.baserates import Group, UniverseReader
from app.services.company_context import CompanyContextService
from app.universe import quality_scores as qs
from app.universe.baserates import sic_division, size_bucket

MIN_N = 30


@dataclass(frozen=True)
class PeerRank:
    score: float
    percentile: float  # share of peers below, plus half the ties
    n: int
    median: float
    group: Group


@dataclass(frozen=True)
class QualityPeers:
    available: bool
    reason: str | None
    as_of: str | None
    altman_z2: PeerRank | None
    piotroski: PeerRank | None
    note: str


@dataclass(frozen=True)
class _Built:
    version: tuple[int, str | None, int]
    obs: list[qs.Observation]
    sic2: dict[str, int]


def _median(v: list[float]) -> float:
    s = sorted(v)
    m = len(s) // 2
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2


class QualityPeerService:
    def __init__(self, reader: UniverseReader, market: str = "US") -> None:
        self._reader, self._market = reader, market
        self._built: _Built | None = None
        self._lock = threading.Lock()

    def _current(self) -> _Built | None:
        version = self._reader.version(self._market)
        if version[0] == 0:
            return None
        with self._lock:
            if self._built is None or self._built.version != version:
                sic = self._reader.sic_codes(self._market)
                data = qs.quality_panel(self._reader.facts(self._market, qs.QUALITY_TAGS))
                self._built = _Built(version, qs.cross_section(data, sic), {e: s // 100 for e, s in sic.items()})
            return self._built

    def _rank(self, b: _Built, attr: str, score: float | None, sic2: int | None, bucket: str | None) -> PeerRank | None:
        """Narrowest group with MIN_N peers: same size and industry, industry, same size and SIC division, division, all.
        Size matters: an industry's filers are mostly small, often loss-making companies whose scores differ from a
        mega cap's for reasons unrelated to quality."""
        if score is None:
            return None
        rows = [(b.sic2.get(o.entity_id), size_bucket(o.revenue), v) for o in b.obs if (v := getattr(o, attr)) is not None]
        division = sic_division(sic2) if sic2 is not None else None
        in_div = (lambda s: s is not None and division[1] <= s <= division[2]) if division else (lambda s: False)
        ladder: list[tuple[Group, list[float]]] = []
        if sic2 is not None and bucket is not None:
            ladder.append((Group(bucket, sic2, False), [v for s, z, v in rows if s == sic2 and z == bucket]))
        if sic2 is not None:
            ladder.append((Group(None, sic2, bucket is not None), [v for s, _, v in rows if s == sic2]))
        if division is not None and bucket is not None:
            ladder.append((Group(bucket, None, True, division=division), [v for s, z, v in rows if in_div(s) and z == bucket]))
        if division is not None:
            ladder.append((Group(None, None, True, division=division), [v for s, _, v in rows if in_div(s)]))
        ladder.append((Group(None, None, bool(ladder)), [v for _, _, v in rows]))
        for i, (g, vals) in enumerate(ladder):
            if len(vals) >= MIN_N or i == len(ladder) - 1:
                return PeerRank(score, qs.rank(vals, score), len(vals), _median(vals), g) if vals else None
        return None

    def for_scores(self, sic: int | None, z2: float | None, f_score: float | None, f_out_of: int | None,
                   revenue: float | None = None) -> QualityPeers:
        b = self._current()
        note = ("Altman is compared on the Z'' scale (book values) for every company, since the market-value Z needs a price "
                "for each peer. Piotroski peers are scored only when all nine signals are available.")
        if b is None:
            return QualityPeers(False, "universe_not_built", None, None, None, note)
        sic2 = sic // 100 if sic and sic > 0 else None
        bucket = size_bucket(revenue) if revenue and revenue > 0 else None
        f = f_score if f_out_of == 9 else None
        if f_score is not None and f_out_of != 9:
            note += f" This company's Piotroski score uses {f_out_of} of 9 signals, so it is not ranked."
        return QualityPeers(True, None, b.version[1], self._rank(b, "altman_z2", z2, sic2, bucket),
                            self._rank(b, "piotroski", f, sic2, bucket), note)


class QualityPeersService:
    """Wires a company's own scores (engine formulas on its filings) to the universe ranking."""

    def __init__(self, companies: CompanyContextService, peers: QualityPeerService) -> None:
        self.companies, self.peers = companies, peers

    def for_company(self, ticker: str) -> QualityPeers:
        c = self.companies.ready(ticker)
        if c.is_ri:
            raise CompanyUnsupported("quality scores are not meaningful for banks and insurers")
        f = self.companies.market.fundamentals(ticker)
        if len(f.annual) < 2:
            raise CompanyUnsupported("quality scores need at least two fiscal years of filings")
        cur, prev = f.annual[-1], f.annual[-2]
        prev2 = f.annual[-3] if len(f.annual) >= 3 else None
        z2 = altman(cur, None, None).score  # sic=None selects the Z'' (book-value) model
        p = piotroski(cur, prev, prev2)
        return self.peers.for_scores(f.sic, z2, p.score, p.out_of, cur.income.revenue)
