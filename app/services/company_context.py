"""Company context service (ADR 019): everything /companies/{t} knows about one company, built once and cached.

Fundamentals, price, macro and beta come from the MarketData repository; the engine derives default assumptions,
scenarios and their values. Raises domain errors (app.core.errors) or data errors (app.data.errors); never HTTP."""
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from app import config
from app.core.cache import TTLCache
from app.core.errors import CompanyUnsupported, InvalidData, InvalidInput, RateLimited
from app.core.ratelimit import TokenBucket
from app.data.errors import DataError, InsufficientHistory, NoFinancials
from app.data.events import Event
from app.data.industry_map import industry_row
from app.data.models import Flag, Fundamentals, Rates
from app.data.normalize import unsupported_reason
from app.engine import residual_income as ri_eng
from app.engine.dcf import value
from app.engine.defaults import MacroInputs, derive_assumptions, scenarios
from app.engine.errors import Unsupported  # base class: catches the engine's and the data layer's
from app.engine.inputs import BaseInputs, base_from_fundamentals
from app.engine.schemas import LIMITS, MIN_SPREAD, Assumptions
from app.repositories.market_data import MarketData
from app.services import ri_context

CTX_TTL = 3600  # seconds: soft TTL (prices move); served stale while one background rebuild runs
CTX_HARD_TTL = 24 * 3600  # older than this a request waits for a rebuild
REFRESH_COOLDOWN = 10.0  # seconds between refreshes of one ticker
BLEND = {"bear": 0.25, "base": 0.50, "bull": 0.25}
Payload = dict  # the JSON body of GET /companies/{t}; typed as a response model in #41


@dataclass
class Ctx:
    base: BaseInputs | ri_eng.RIBase
    payload: Payload
    made: float = field(default_factory=time.time)

    @property
    def is_ri(self) -> bool:
        return self.payload.get("model") == "ri"


def data_version(f: Fundamentals, prices_as_of: date, rf_as_of: date | None = None) -> dict[str, object]:
    """What the numbers are built from (#45): the newest filed period (10-K or 10-Q) and its accession, when fundamentals
    were fetched, the price date and the risk-free date. `key` packs the parts that change a valuation,
    n{normalizer}:{accession}:{price date}:{risk-free date}; snapshots store it and the company ETag derives from it."""
    periods = [*f.annual, *f.quarterly]
    newest = max(periods, key=lambda p: (p.period.filed, p.period.end)) if periods else None
    filing, accn = None, None
    if newest is not None:
        p = newest.period
        filing = {"form": "10-K" if p.kind == "FY" else "10-Q", "filed": p.filed.isoformat(), "period_end": p.end.isoformat(),
                  "fiscal_year": p.fiscal_year, "fiscal_quarter": p.fiscal_quarter if p.kind == "Q" else None}
        same = [s for s in newest.sources.values() if s.filed == p.filed and s.accn]
        accn = same[0].accn if same else None
    rf = rf_as_of.isoformat() if rf_as_of else None
    return {"normalizer": config.NORMALIZER_VERSION, "latest_filing": filing, "accession": accn,
            "fundamentals_as_of": f.as_of.isoformat(), "prices_as_of": prices_as_of.isoformat(), "rf_as_of": rf,
            "key": f"n{config.NORMALIZER_VERSION}:{accn or (filing or {}).get('filed', '-')}:{prices_as_of.isoformat()}:{rf or '-'}"}


def _unsupported(ticker: str, reason: str, **meta: object) -> Ctx:
    return Ctx(BaseInputs(1, 0, 0, 0, 0, 0, 0, 1), {"status": "unsupported", "reason": reason, "ticker": ticker.upper(), **meta})


def reliability(p: Payload) -> dict:
    """level: ok | low (a critical data_quality flag, a missing core input, a non-positive base, unordered scenarios or a base more than 3x from the price) |
    unusable (a non-finite scenario value, or base <= 0 for a profitable company: 'not meaningful'). Numbers are never altered."""
    sv, reasons, level = p["scenario_values"], [], "ok"
    crit = [d["msg"] for d in p["data_quality"] if d["severity"] == "critical"]
    if crit:
        level, reasons = "low", [f"critical input: {m}" for m in crit]
    vals = [sv.get(k) for k in ("bear", "base", "bull")]
    if any(v is None or not math.isfinite(v) for v in vals):
        return {"level": "unusable", "reasons": reasons + ["a scenario value is not finite"]}
    if sv["base"] <= 0:
        last = (p.get("history") or [{}])[-1]
        profitable = (last.get("ebit_margin") or last.get("roe") or 0) > 0
        if profitable:
            return {"level": "unusable", "reasons": reasons + ["base value <= 0 for a profitable company: not meaningful (check inputs, model fit)"]}
        level = "low"
        reasons.append("base value <= 0 (loss-making company)")
    if not vals[0] <= vals[1] <= vals[2]:
        level = "low"
        reasons.append("scenario values not ordered bear <= base <= bull")
    price = p.get("price")
    if price and price > 0 and not 1 / 3 <= sv["base"] / price <= 3:  # a DCF this far from the market is more often an input or model-fit problem than a finding
        level = "low"
        reasons.append(f"base value is {sv['base'] / price:.1f}x the price, more than 3x away: check the inputs and whether this model fits the company")
    return {"level": level, "reasons": reasons}


def ri_assumptions(a: Assumptions | ri_eng.RIAssumptions) -> ri_eng.RIAssumptions:
    if not isinstance(a, ri_eng.RIAssumptions):
        raise InvalidInput("residual-income company: send RI assumptions")
    return a


BREAKEVEN_MARGIN = 0.01  # terminal growth above breakeven inflation + 1 pt implies real growth forever above ~1%


def rate_context(r: Rates, a: Assumptions, prov: dict[str, str]) -> list[dict]:
    """Market-rate cross-checks (#109): breakeven inflation vs terminal growth, and the Baa spread next to Kd.
    Adds provenance text and data-quality notes only; never changes an assumption (Kd itself is #318)."""
    notes: list[dict] = []
    be = r.breakeven_10y
    if be is not None and a.terminal_growth > be.value + BREAKEVEN_MARGIN:
        notes.append({"field": "terminal_growth", "severity": "info",
                      "msg": f"terminal growth {a.terminal_growth:.2%} is more than 1 pt above 10y breakeven inflation "
                             f"{be.value:.2%} ({be.source}, {be.as_of}): it assumes real growth above about 1% forever"})
    if be is not None and "terminal_growth" in prov:
        prov["terminal_growth"] += f" · 10y breakeven inflation {be.value:.2%} ({be.source}, {be.as_of})"
    sp = r.baa_spread
    if sp is not None and "cost_of_debt_pretax" in prov:
        prov["cost_of_debt_pretax"] += (f" · cross-check: risk-free + Baa spread = {a.risk_free + sp.value:.2%} "
                                        f"({sp.source} {sp.value:.2%}, {sp.as_of})")
    for x in r.flags:
        notes.append({"field": x.code, "severity": x.severity, "msg": x.message or x.code})
    return notes


EVENT_DAYS = 365  # events shown in the data-quality panel: the last year (the events endpoint keeps three)
EVENT_NOTES = 5
RESTATE_NOTE_MIN = 0.05


def event_notes(events: list[Event], today: date | None = None) -> list[dict]:
    """Recent red 8-K items (warn) and large restatements (info) as data-quality notes (#102); amber 8-K items are too
    routine for the panel and stay on GET /companies/{t}/events."""
    cut = (today or date.today()) - timedelta(days=EVENT_DAYS)
    notes: list[dict] = []
    for e in events:
        if e.filed < cut:
            continue
        if e.kind == "8-K" and e.severity == "red":
            notes.append({"field": f"event:8-K {e.code}", "severity": "warn", "msg": f"{e.title}, filed {e.filed} ({e.url})"})
        elif e.kind == "restatement" and abs(e.change or 0) >= RESTATE_NOTE_MIN \
                and not any(n["field"] == f"event:restatement {e.code}" for n in notes):  # one note per concept (latest)
            notes.append({"field": f"event:restatement {e.code}", "severity": "info", "msg": f"{e.title} ({e.url})"})
    return notes[:EVENT_NOTES]


# Flags the normaliser already corrected and verified (against the cover-page share count): shown as a note, not a warning.
AUTO_CORRECTED = {"shares_unit_rescaled"}


def flag_notes(flags: list[Flag], sector_model: str) -> list[dict[str, str]]:
    """Data-quality notes from normaliser flags: one note per (code, severity), not one per period.

    A filer that reports shares in millions trips `shares_unit_rescaled` for every period (KO showed four near-identical
    warnings); the grouped note keeps the latest period's message and says how many periods share it.
    """
    groups: dict[tuple[str, str], list[Flag]] = {}
    for x in flags:
        sev = "info" if x.code in AUTO_CORRECTED else x.severity
        if x.code.startswith(("quarter_gap", "tag_fallback")) or (x.code == "sector_unsupported" and sector_model == "residual_income"):
            continue
        if sev in ("warn", "critical") or x.code in AUTO_CORRECTED:
            groups.setdefault((x.code, sev), []).append(x)
    notes = []
    for (_, sev), xs in groups.items():
        dated = sorted((x for x in xs if x.period), key=lambda x: x.period)  # type: ignore[arg-type, return-value]
        last = dated[-1] if dated else xs[-1]
        msg = last.message or last.code
        if len(xs) > 1:
            span = f", {dated[0].period} to {dated[-1].period}" if len(dated) > 1 else ""
            msg += f" (same in {len(xs)} periods{span})"
        notes.append({"field": last.field or last.code, "severity": sev, "msg": msg})
    return notes


class CompanyContextService:
    def __init__(self, market: MarketData, ttl: float = CTX_TTL, clock: Callable[[], float] = time.time):
        self.market = market
        self.ttl = ttl
        self._clock = clock
        # bounded, single-flight, stale-while-revalidate (#42); single worker per ADR 021
        self._cache: TTLCache[str, Ctx] = TTLCache("company_context", maxsize=128, soft_ttl=ttl,
                                                   hard_ttl=max(ttl, CTX_HARD_TTL), clock=clock)
        # 10 at once, then one every 2 s: browsing is far below this, scripted ticker enumeration is not
        self._new_companies = TokenBucket("new_companies", rate=0.5, burst=10)
        self._last_refresh: dict[str, float] = {}

    def clear(self, ticker: str | None = None) -> None:
        if ticker is None:
            self._cache.clear()
        else:
            self._cache.invalidate(ticker.upper())

    def get(self, ticker: str) -> Ctx:
        """Context for any known company, including an 'unsupported' payload. Unknown ticker / upstream outage: DataError."""
        t = ticker.upper()
        if t not in self._cache:  # a cold company means upstream fetches: cap how fast new ones can be opened (#36)
            wait = self._new_companies.try_acquire()
            if wait:
                raise RateLimited("too many new companies opened at once; try again shortly", wait)
        return self._cache.get(t, lambda: self._load(t))

    def _load(self, t: str) -> Ctx:
        try:
            c = self._build(t)
        except ValueError as e:  # e.g. no revenue / share count
            raise InvalidData(str(e)) from e
        c.made = self._clock()
        return c

    def refresh(self, ticker: str) -> Ctx:
        """Re-check upstream (submissions-first, ADR 022) and prices, then rebuild. At most once per 10 s per ticker.
        If upstream is down the error propagates and the cached context stays in place."""
        t = ticker.upper()
        wait = self._refresh_cooldown(t)
        if wait:
            raise RateLimited(f"{t} was refreshed moments ago", wait)
        self.market.refresh(t)
        self.clear(t)
        return self._cache.get(t, lambda: self._load(t))  # a known ticker: not counted as a new company

    def _refresh_cooldown(self, t: str) -> float:
        now = self._clock()
        last = self._last_refresh.get(t)
        if last is not None and now - last < REFRESH_COOLDOWN:
            return REFRESH_COOLDOWN - (now - last)
        self._last_refresh[t] = now
        if len(self._last_refresh) > 1024:
            self._last_refresh.pop(next(iter(self._last_refresh)))
        return 0.0

    def ready(self, ticker: str) -> Ctx:
        """Context of a company that can be valued; otherwise CompanyUnsupported."""
        c = self.get(ticker)
        if c.payload["status"] != "ready":
            raise CompanyUnsupported(c.payload["reason"])
        return c

    # ---- building

    def _build(self, ticker: str) -> Ctx:
        try:
            f = self.market.fundamentals(ticker)
        except NoFinancials:  # no us-gaap facts: foreign private issuer (IFRS / 20-F)
            try:
                name = self.market.company_name(ticker)
            except DataError:
                name = ""
            return _unsupported(ticker, "Foreign private issuer: files IFRS (20-F/40-F), not supported", name=name)
        try:
            ctx = self._build_inner(ticker, f)
        except Unsupported as e:
            return _unsupported(ticker, f"Insufficient US-GAAP data: {e.message}", name=f.name)
        if ctx.payload["status"] == "ready":
            ctx.payload["reliability"] = reliability(ctx.payload)
        return ctx

    def _build_inner(self, ticker: str, f: Fundamentals) -> Ctx:
        px = self.market.prices(ticker)
        meta = {"ticker": f.ticker, "name": f.name, "sector": px.sector, "industry": px.industry, "sector_model": f.sector_model,
                "as_of": px.last_date.isoformat(), "price": px.last_price, "sic": f.sic,
                "latest_filing": f.latest_filing.isoformat() if f.latest_filing else None,
                "data_version": data_version(f, px.last_date)}
        if f.sector_model != "fcff" and f.sector_model != "residual_income":
            return Ctx(BaseInputs(1, 0, 0, 0, 0, 0, 0, 1), {"status": "unsupported", "reason": unsupported_reason(f.sic), **meta})
        ri = f.sector_model == "residual_income"
        base = None if ri else base_from_fundamentals(f, px.last_price, px.splits, px.market_cap)
        dq = flag_notes(f.quality.flags, f.sector_model)
        ind = asof = None
        try:
            mc = self.market.macro()
            ind = industry_row(mc.industry, px.industry, f.sic)
            rf, erp = mc.rf_10y, mc.erp
            asof = f"{mc.erp_year}-01-01" if mc.erp_year else None
            dq += [{"field": x.code, "severity": x.severity, "msg": x.message or x.code} for x in mc.flags]
            meta["data_version"] = data_version(f, px.last_date, mc.rf_date)
        except DataError:
            rf, erp = 0.045, 0.045
            dq.append({"field": "risk_free", "severity": "warn", "msg": "FRED unavailable; using 4.5% risk-free"})
        try:
            b = self.market.beta(ticker)
        except (InsufficientHistory, DataError):
            b = None
        macro = MacroInputs(risk_free=rf, erp=erp, beta_adjusted=b, damodaran_asof=asof)
        if ind and not ri:  # financials: unlevered beta x D/E is meaningless and the RI model has its own inputs
            macro.industry_beta, macro.industry_ev_ebitda = ind.unlevered_beta, ind.ev_ebitda
            raw = ind.ev_ebitda
            dq.append({"field": "industry", "severity": "info", "msg": f"Damodaran industry: {ind.name} (unlevered beta {ind.unlevered_beta}"
                       + (f", EV/EBITDA {raw:.1f}x" + (f" clamped to {min(max(raw, 6), 25):g}x" if not 6 <= raw <= 25 else "") if raw else "") + ")"})
        try:
            dq += event_notes(self.market.events(ticker))
        except DataError:
            pass  # events are context; the valuation never waits on them
        weekly = [[x.date.isoformat(), round(x.close, 2)] for x in px.bars[::5][-262:]]  # ~5y of weekly closes
        if ri:
            rbase, payload = ri_context.build(f, px, macro, meta, dq, weekly)
            return Ctx(rbase, payload)
        a, prov, ddq, anchors = derive_assumptions(f, macro, base)
        ddq += rate_context(self.market.rates(), a, prov)
        sc = scenarios(a, anchors)
        sv = {k: value(base, getattr(sc, k), reverse=False).value_per_share for k in BLEND}
        sv["blended"] = sum(sv[k] * w for k, w in BLEND.items())
        hist = []
        for p in list(f.annual[-5:]) + ([f.ttm] if f.ttm else []):
            i, c = p.income, p.cashflow
            rev = i.revenue
            hist.append({"label": "TTM" if p is f.ttm else f"FY{p.period.fiscal_year}", "revenue": rev / 1e6 if rev else None,
                         "ebit_margin": i.ebit / rev if rev and i.ebit is not None else None,
                         "fcf": c.fcf / 1e6 if c.fcf is not None else None, "capex_pct": c.capex / rev if rev and c.capex is not None else None,
                         "da_pct": i.da / rev if rev and i.da is not None else None})
        payload = {"status": "ready", "model": "fcff", **meta, "price_history": weekly, "history": hist, "data_quality": dq + ddq,
                   "default_assumptions": sc.model_dump(), "default_provenance": prov, "scenario_values": sv,
                   "limits": {k: list(v) for k, v in LIMITS.items()}, "min_wacc_spread": MIN_SPREAD}
        return Ctx(base, payload)
