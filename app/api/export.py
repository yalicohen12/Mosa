"""Export controller (#117, ADR 019): HTTP shapes only; the workbook is built by ExcelExportService."""
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app import config
from app.api.deps import Companies
from app.api.limits import compute_limit
from app.api.params import Ticker
from app.api.routes import ValuationRequest
from app.services.excel_export import XLSX, ExcelExportService

router = APIRouter(prefix="/api", tags=["export"])


def excel_service(companies: Companies) -> ExcelExportService:
    return ExcelExportService(companies, config.ENGINE_VERSION)


Service = Annotated[ExcelExportService, Depends(excel_service)]


@router.post("/companies/{ticker}/export.xlsx", response_class=Response, dependencies=[Depends(compute_limit)],
             responses={200: {"content": {XLSX: {}}, "description": "DCF workbook with live formulas"},
                        422: {"description": "invalid assumptions, or a residual-income company"}})
def export_xlsx(ticker: Ticker, req: ValuationRequest, svc: Service) -> Response:
    """The DCF for these assumptions as an Excel workbook whose formulas recompute from its input cells."""
    name, data = svc.workbook(ticker, req.assumptions)
    return Response(content=data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})
