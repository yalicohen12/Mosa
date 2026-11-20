"""US adapter: SEC XBRL frames (one tag x unit x period for every filer per request).

Frame ids: annual durations are `CY2019`; balance-sheet instants use the year-end quarter `CY2019Q4I`.
SEC maps each filer's fiscal period to the calendar frame it overlaps most, so non-December year ends
land in the nearest calendar year. Requests go through the shared EDGAR limiter in `app.data.edgar`.
"""
from collections.abc import Callable
from typing import Any

import httpx

from app.universe.models import Entity, Fact, FrameJob

MARKET = "US"
SOURCE = "sec-frames"
URL = "https://data.sec.gov/api/xbrl/frames/{taxonomy}/{tag}/{unit}/{period}.json"

# (taxonomy, tag, unit, instant?): 25 series that feed base rates, sector percentiles, peers and the screener
SERIES: list[tuple[str, str, str, bool]] = [
    ("us-gaap", "Revenues", "USD", False),
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax", "USD", False),
    ("us-gaap", "SalesRevenueNet", "USD", False),
    ("us-gaap", "GrossProfit", "USD", False),
    ("us-gaap", "OperatingIncomeLoss", "USD", False),
    ("us-gaap", "NetIncomeLoss", "USD", False),
    ("us-gaap", "IncomeTaxExpenseBenefit", "USD", False),
    ("us-gaap", "InterestExpense", "USD", False),
    ("us-gaap", "ResearchAndDevelopmentExpense", "USD", False),
    ("us-gaap", "DepreciationDepletionAndAmortization", "USD", False),
    ("us-gaap", "ShareBasedCompensation", "USD", False),
    ("us-gaap", "NetCashProvidedByUsedInOperatingActivities", "USD", False),
    ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment", "USD", False),
    ("us-gaap", "PaymentsForRepurchaseOfCommonStock", "USD", False),
    ("us-gaap", "PaymentsOfDividends", "USD", False),
    ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding", "shares", False),
    ("us-gaap", "Assets", "USD", True),
    ("us-gaap", "Liabilities", "USD", True),
    ("us-gaap", "AssetsCurrent", "USD", True),
    ("us-gaap", "LiabilitiesCurrent", "USD", True),
    ("us-gaap", "StockholdersEquity", "USD", True),
    ("us-gaap", "CashAndCashEquivalentsAtCarryingValue", "USD", True),
    ("us-gaap", "LongTermDebt", "USD", True),
    ("us-gaap", "RetainedEarningsAccumulatedDeficit", "USD", True),
    ("us-gaap", "Goodwill", "USD", True),
]

Getter = Callable[[str], httpx.Response]


def parse_frame(job: FrameJob, payload: dict[str, Any]) -> tuple[list[Fact], list[Entity]]:
    """Pure: frames JSON -> facts and entities. Skips rows without a CIK or a numeric value."""
    currency = job.unit if job.unit not in ("shares", "pure") else None
    facts: list[Fact] = []
    entities: list[Entity] = []
    for row in payload.get("data", []):
        cik, val = row.get("cik"), row.get("val")
        if cik is None or isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        eid = f"{int(cik):010d}"
        facts.append(Fact(market=MARKET, entity_id=eid, source=SOURCE, taxonomy=job.taxonomy, tag=job.tag, period=job.period,
                          value=float(val), unit=job.unit, currency=currency, period_end=row.get("end"), accession=row.get("accn")))
        entities.append(Entity(market=MARKET, entity_id=eid, name=row.get("entityName"), location=row.get("loc")))
    return facts, entities


class SecFramesSource:
    market = MARKET
    source = SOURCE

    def __init__(self, get: Getter | None = None):
        if get is None:
            from app.data.edgar import _get as get  # shared EDGAR rate limiter and retries
        self._get = get

    def jobs(self, years: list[int]) -> list[FrameJob]:
        return [FrameJob(tx, tag, unit, f"CY{y}Q4I" if instant else f"CY{y}") for y in years for tx, tag, unit, instant in SERIES]

    def fetch(self, job: FrameJob) -> tuple[list[Fact], list[Entity]]:
        r = self._get(URL.format(taxonomy=job.taxonomy, tag=job.tag, unit=job.unit, period=job.period))
        if r.status_code == 404:  # the tag was not used in that period
            return [], []
        return parse_frame(job, r.json())
