"""Valuation-file controller (#23, ADR 019): HTTP shapes and wiring only; rules live in ValuationFileService.

The browser saves the exported JSON as `<TICKER>-<date>.mosa.json` and posts a chosen file back to /import. An invalid
file fails pydantic validation with a 422 that names the field (e.g. `format`: "Input should be 'mosa.valuation/1'")."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app import config
from app.api.deps import Companies
from app.api.limits import compute_limit
from app.api.params import Ticker
from app.repositories.snapshots import SnapshotAssumptions
from app.services.company_adapters import CompanyValuator
from app.services.valuation_file import FileMonteCarlo, Imported, MosaValuationFile, ValuationFileService

router = APIRouter(prefix="/api", tags=["valuation-file"])


class ValuationFileExport(BaseModel):
    assumptions: SnapshotAssumptions
    montecarlo: FileMonteCarlo | None = None
    note: str | None = Field(default=None, max_length=2000)


def valuation_file_service(companies: Companies) -> ValuationFileService:
    return ValuationFileService(CompanyValuator(companies), config.ENGINE_VERSION)


Service = Annotated[ValuationFileService, Depends(valuation_file_service)]


@router.post("/companies/{ticker}/valuation-file", response_model=MosaValuationFile, dependencies=[Depends(compute_limit)])
def export_valuation_file(ticker: Ticker, req: ValuationFileExport, svc: Service) -> MosaValuationFile:
    """Write the current assumptions as a `mosa.valuation/1` document; the value in it is recomputed here."""
    return svc.export(ticker, req.assumptions, req.montecarlo, req.note)


@router.post("/valuation-file/import", response_model=Imported, responses={422: {"description": "not a valid mosa.valuation/1 file"}},
             dependencies=[Depends(compute_limit)])
def import_valuation_file(f: MosaValuationFile, svc: Service) -> Imported:
    """Re-run a file's assumptions on today's data; `data_changed` says whether the inputs moved since it was written."""
    return svc.import_(f)
