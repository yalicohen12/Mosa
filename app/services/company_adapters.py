"""Adapters from the company context to the ports other services declare (ADR 019): the snapshot and re-run services'
Valuator / CurrentData, and the watchlist's Quoter. They keep those services free of the context's payload shape."""
import math
from dataclasses import asdict

from app import config
from app.core.errors import DomainError, InvalidInput
from app.data.errors import DataError, NoFinancials, TickerNotFound
from app.engine import residual_income as ri_eng
from app.engine.dcf import value
from app.engine.residual_income import RIAssumptions
from app.engine.schemas import Assumptions
from app.repositories.snapshots import SnapshotAssumptions
from app.services.company_context import CompanyContextService, Payload, ri_assumptions
from app.services.events import EventsService
from app.services.rerun import Current
from app.services.snapshots import Valued
from app.services.watchlists import Quote, QuoteError, RedFlag


def data_version(p: Payload) -> str:
    """The payload's data-version key (#45); older payloads fall back to normalizer:last period:price date."""
    dv = p.get("data_version")
    if isinstance(dv, dict) and dv.get("key"):
        return str(dv["key"])
    last = (p.get("history") or [{}])[-1].get("label", "")
    return f"n{config.NORMALIZER_VERSION}:{last}:{p.get('as_of')}"


class CompanyValuator:
    """Values submitted assumptions on today's context (snapshots) and returns today's inputs (snapshot re-runs)."""

    def __init__(self, companies: CompanyContextService):
        self.companies = companies

    def value(self, ticker: str, assumptions: SnapshotAssumptions) -> Valued:
        c = self.companies.ready(ticker)
        p = c.payload
        if c.is_ri:
            res = ri_eng.ri_value(c.base, ri_assumptions(assumptions), reverse=False)
        elif isinstance(assumptions, Assumptions):
            res = value(c.base, assumptions, reverse=False)
        else:
            raise InvalidInput("DCF company: send DCF assumptions", code="invalid_assumptions")
        if not math.isfinite(res.value_per_share):
            raise InvalidInput("these assumptions give no finite value per share; nothing saved", code="not_meaningful")
        digest = {k: v for k, v in asdict(c.base).items() if v is None or isinstance(v, (str, int, float, bool))}
        return Valued(value_per_share=float(res.value_per_share), price=p.get("price"), price_as_of=p.get("as_of"),
                      data_version=data_version(p), inputs_digest=digest)

    def current(self, ticker: str) -> Current:
        c = self.companies.ready(ticker)
        p = c.payload
        d = p["default_assumptions"]["base"]
        defaults = RIAssumptions.model_validate(d) if c.is_ri else Assumptions.model_validate(d)
        return Current(model="ri" if c.is_ri else "dcf", base=c.base, defaults=defaults, price=p.get("price"),
                       price_as_of=p.get("as_of"), data_version=data_version(p))


class CompanyQuoter:
    """Watchlist quotes from the company context; a company that can't be loaded becomes a QuoteError, not a failure."""

    def __init__(self, companies: CompanyContextService):
        self.companies = companies

    def quote(self, ticker: str) -> Quote:
        try:
            p = self.companies.get(ticker).payload
        except DataError as e:
            raise QuoteError(e.code, f"{e.code}: {e.message}", not_found=isinstance(e, (TickerNotFound, NoFinancials))) from e
        except DomainError as e:
            raise QuoteError(e.code, e.message, not_found=e.kind == "not_found") from e
        v = (p.get("scenario_values") or {}).get("blended")
        try:
            flags = tuple(RedFlag(filed=e.filed, title=e.title, url=e.url) for e in EventsService(self.companies.market).recent_red(ticker))
        except DataError:
            flags = ()  # events are context; a quote never fails on them
        return Quote(name=p.get("name"), price=p.get("price"), value=v if isinstance(v, (int, float)) and math.isfinite(v) else None,
                     latest_filing=p.get("latest_filing"), red_flags=flags)
