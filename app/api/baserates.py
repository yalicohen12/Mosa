"""Base-rate controller (ADR 019): HTTP shapes and wiring only; rules live in BaseRateService, SQL in UniverseRepository."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel

from app.api import routes
from app.services.baserates import MIN_N, BaseRateService, CompanyRates, Rate
from app.universe import baserates
from app.universe.repository import UniverseRepository

router = APIRouter(prefix="/api", tags=["baserates"])
Ticker = Annotated[str, Path(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]
Metric = Literal["rev_cagr_1y", "rev_cagr_3y", "rev_cagr_5y", "ebit_margin", "ebit_margin_change_5y", "capex_pct_rev"]
Bucket = Literal["<1B", "1B-10B", "10B-100B", "100B+"]
assert set(Metric.__args__) == set(baserates.METRICS) and set(Bucket.__args__) == {b[0] for b in baserates.SIZE_BUCKETS}

NOTE = ("Company-years from SEC XBRL frames. Survivors and acquisitions are included, so growth rates lean high; "
        "treat this as an outside view, not a forecast.")


class GroupOut(BaseModel):
    bucket: str | None
    sic2: int | None
    label: str
    widened: bool


class RateOut(BaseModel):
    metric: str
    group: GroupOut
    n: int
    min_n: int
    percentiles: dict[str, float] | None
    quantiles: list[float] | None  # p1..p99, for placing a value; null when n < min_n
    first_year: int | None
    last_year: int | None

    @classmethod
    def of(cls, r: Rate) -> "RateOut":
        s = r.summary
        return cls(metric=r.metric, group=GroupOut(bucket=r.group.bucket, sic2=r.group.sic2, label=r.group.label, widened=r.group.widened),
                   n=s.n, min_n=MIN_N, percentiles=s.percentiles, quantiles=s.quantiles, first_year=s.first_year, last_year=s.last_year)


class BaseRateOut(BaseModel):
    available: bool
    reason: str | None = None  # universe_not_built | not_applicable_financials
    as_of: str | None = None
    note: str = NOTE
    rate: RateOut | None = None


class CompanyBaseRatesOut(BaseModel):
    available: bool
    reason: str | None = None
    as_of: str | None = None
    note: str = NOTE
    bucket: str | None = None
    sic2: int | None = None
    metrics: dict[str, RateOut] = {}


_service = BaseRateService(UniverseRepository())  # one instance: it holds the in-memory panel across requests


def baserate_service() -> BaseRateService:
    return _service


Service = Annotated[BaseRateService, Depends(baserate_service)]


@router.get("/baserates", response_model=BaseRateOut)
def baserate(svc: Service, metric: Metric, bucket: Bucket | None = None,
             sic2: Annotated[int | None, Query(ge=1, le=99)] = None) -> BaseRateOut:
    rate, as_of = svc.query(metric, bucket, sic2)
    if rate is None:
        return BaseRateOut(available=False, reason="universe_not_built")
    return BaseRateOut(available=True, as_of=as_of, rate=RateOut.of(rate))


@router.get("/companies/{ticker}/baserates", response_model=CompanyBaseRatesOut)
def company_baserates(ticker: Ticker, svc: Service) -> CompanyBaseRatesOut:
    c = routes._ready(ticker)  # adapter to the existing company context; moves into a company service with #40
    if c.payload.get("model") == "ri":
        return CompanyBaseRatesOut(available=False, reason="not_applicable_financials")
    revenue_usd = getattr(c.base, "revenue_ttm", 0.0) * 1e6  # BaseInputs is in $M
    r: CompanyRates = svc.for_company(revenue_usd, c.payload.get("sic"))
    if not r.available:
        return CompanyBaseRatesOut(available=False, reason=r.reason)
    return CompanyBaseRatesOut(available=True, as_of=r.as_of, bucket=r.bucket, sic2=r.sic2,
                               metrics={m: RateOut.of(x) for m, x in r.rates.items()})
