"""Portable valuation files, `mosa.valuation/1` (#23, ADR 019 service): no FastAPI, no SQL.

A file carries what is needed to reproduce a valuation (ticker, model, assumptions, optional Monte Carlo config and
seed) plus what it said when it was written (value, price, data and engine versions). Values in a file are never
trusted: export recomputes them on the server, and import re-runs the assumptions on today's data and reports both."""
import math
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.errors import InvalidInput
from app.engine import attribution as attr
from app.engine.residual_income import RIAssumptions
from app.engine.schemas import ASSUMPTIONS_VERSION, MCConfig
from app.repositories.snapshots import SnapshotAssumptions
from app.services.snapshots import Valued

FORMAT = "mosa.valuation/1"
TickerStr = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileMonteCarlo(_Strict):
    """Enough to re-run the same simulation: the distributions (None = defaults centred on the assumptions) and the seed."""
    config: MCConfig | None = None
    n: int = Field(default=10000, ge=500, le=50000)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)


class FileData(_Strict):
    """The data the value was computed on: normalizer version, latest fiscal period and price date (see data_version)."""
    version: str = Field(max_length=200)
    price: float | None = None
    price_as_of: str | None = Field(default=None, max_length=40)


class FileResult(_Strict):
    value_per_share: float
    margin_of_safety: float | None = None  # 1 - price / value


class FileProducer(_Strict):
    app: Literal["mosa"] = "mosa"
    engine_version: str = Field(max_length=80)
    assumptions_version: int = Field(ge=1)


class MosaValuationFile(_Strict):
    """A portable valuation. JSON Schema: docs/schemas/mosa.valuation-1.schema.json."""
    format: Literal["mosa.valuation/1"]
    ticker: TickerStr
    created_at: str = Field(max_length=40)
    model: Literal["dcf", "ri"]
    assumptions: SnapshotAssumptions
    montecarlo: FileMonteCarlo | None = None
    data: FileData
    result: FileResult
    producer: FileProducer
    note: str | None = Field(default=None, max_length=2000)


class Imported(_Strict):
    """An imported file re-run on today's data. When the data version is unchanged, value_now == file.result.value_per_share."""
    file: MosaValuationFile
    value_now: float
    price_now: float | None
    price_as_of_now: str | None
    data_version_now: str
    margin_of_safety_now: float | None
    data_changed: bool
    engine_changed: bool


class Valuator(Protocol):
    def value(self, ticker: str, assumptions: SnapshotAssumptions) -> Valued: ...


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def model_of(a: SnapshotAssumptions) -> Literal["dcf", "ri"]:
    return "ri" if isinstance(a, RIAssumptions) else "dcf"


class ValuationFileService:
    def __init__(self, valuator: Valuator, engine_version: str, clock: Callable[[], str] = _now) -> None:
        self._valuator, self._engine_version, self._clock = valuator, engine_version, clock

    def export(self, ticker: str, assumptions: SnapshotAssumptions, montecarlo: FileMonteCarlo | None = None,
               note: str | None = None) -> MosaValuationFile:
        t = ticker.upper()
        v = self._valuator.value(t, assumptions)
        if not math.isfinite(v.value_per_share):
            raise InvalidInput("these assumptions give no finite value per share", code="not_meaningful")
        return MosaValuationFile(
            format=FORMAT, ticker=t, created_at=self._clock(), model=model_of(assumptions), assumptions=assumptions,
            montecarlo=montecarlo, data=FileData(version=v.data_version, price=v.price, price_as_of=v.price_as_of),
            result=FileResult(value_per_share=v.value_per_share, margin_of_safety=attr.mos(v.price, v.value_per_share)),
            producer=FileProducer(engine_version=self._engine_version, assumptions_version=ASSUMPTIONS_VERSION),
            note=note or None)

    def import_(self, f: MosaValuationFile) -> Imported:
        v = self._valuator.value(f.ticker.upper(), f.assumptions)
        return Imported(file=f, value_now=v.value_per_share, price_now=v.price, price_as_of_now=v.price_as_of,
                        data_version_now=v.data_version, margin_of_safety_now=attr.mos(v.price, v.value_per_share),
                        data_changed=v.data_version != f.data.version,
                        engine_changed=f.producer.engine_version != self._engine_version)
