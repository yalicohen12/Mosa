"""Scenario controller (ADR 019): HTTP shapes and wiring only; rules live in ScenarioService, SQL in ScenarioRepository."""
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from pydantic import BaseModel, Field

from app.api.deps import Companies
from app.api.errors import ApiError
from app.engine.residual_income import RIAssumptions
from app.repositories.scenarios import DuplicateName, ScenarioRecord, ScenarioRepository
from app.repositories.snapshots import SnapshotAssumptions
from app.services.scenarios import InvalidName, ScenarioNotFound, ScenarioService

router = APIRouter(prefix="/api", tags=["scenarios"])
Ticker = Annotated[str, Path(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]
ScenarioId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]
Name = Annotated[str, Field(min_length=1, max_length=80)]


class ScenarioCreate(BaseModel):
    name: Name
    assumptions: SnapshotAssumptions


class ScenarioUpdate(BaseModel):
    name: Name | None = None
    assumptions: SnapshotAssumptions | None = None


class ScenarioOut(BaseModel):
    id: str
    ticker: str
    name: str
    assumptions: SnapshotAssumptions
    created_at: str
    updated_at: str

    @classmethod
    def of(cls, r: ScenarioRecord) -> "ScenarioOut":
        return cls(**r.model_dump(include=set(cls.model_fields)))


def scenario_service() -> ScenarioService:
    return ScenarioService(ScenarioRepository())


Service = Annotated[ScenarioService, Depends(scenario_service)]


def _check_model(companies: Companies, ticker: str, a: SnapshotAssumptions) -> None:
    """Scenarios must match the company's model (DCF vs residual income), or loading one later would fail."""
    is_ri = companies.ready(ticker).is_ri
    if is_ri != isinstance(a, RIAssumptions):
        raise ApiError(422, "invalid_assumptions", f"{ticker.upper()} uses the {'residual income' if is_ri else 'DCF'} model")


def _duplicate(name: str) -> ApiError:
    return ApiError(409, "duplicate_name", f"a scenario named {name!r} already exists for this company")


@router.get("/companies/{ticker}/scenarios", response_model=list[ScenarioOut])
def list_scenarios(ticker: Ticker, svc: Service) -> list[ScenarioOut]:
    return [ScenarioOut.of(r) for r in svc.list(ticker)]


@router.post("/companies/{ticker}/scenarios", response_model=ScenarioOut, status_code=201,
             responses={409: {"description": "duplicate name"}})
def create_scenario(ticker: Ticker, req: ScenarioCreate, svc: Service, companies: Companies) -> ScenarioOut:
    _check_model(companies, ticker, req.assumptions)
    try:
        return ScenarioOut.of(svc.create(ticker, req.name, req.assumptions))
    except DuplicateName as e:
        raise _duplicate(req.name) from e
    except InvalidName as e:
        raise ApiError(422, "invalid_input", str(e)) from e


@router.put("/scenarios/{scenario_id}", response_model=ScenarioOut, responses={404: {}, 409: {"description": "duplicate name"}})
def update_scenario(scenario_id: ScenarioId, req: ScenarioUpdate, svc: Service, companies: Companies) -> ScenarioOut:
    try:
        if req.assumptions is not None:
            _check_model(companies, svc.get(scenario_id).ticker, req.assumptions)
        return ScenarioOut.of(svc.update(scenario_id, req.name, req.assumptions))
    except ScenarioNotFound as e:
        raise ApiError(404, "not_found", "scenario not found") from e
    except DuplicateName as e:
        raise _duplicate(req.name or "") from e
    except InvalidName as e:
        raise ApiError(422, "invalid_input", str(e)) from e


@router.delete("/scenarios/{scenario_id}", status_code=204, responses={404: {}})
def delete_scenario(scenario_id: ScenarioId, svc: Service) -> Response:
    try:
        svc.delete(scenario_id)
    except ScenarioNotFound as e:
        raise ApiError(404, "not_found", "scenario not found") from e
    return Response(status_code=204)
