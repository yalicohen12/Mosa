"""Structured API errors: every error body is {detail, code, message, retryable}.

`detail` keeps its old shape (a string, or pydantic's list for request validation), so existing clients keep working;
new clients switch on `code` instead of parsing the text or guessing from the status."""
import math

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.core.errors import DomainError, RateLimited
from app.data.errors import DataError, NoFinancials, TickerNotFound
from app.engine.errors import Unsupported as EngineUnsupported

RETRYABLE = {"edgar_unavailable", "price_unavailable", "macro_unavailable", "data_error", "internal"}
_BY_STATUS = {400: "bad_request", 413: "payload_too_large", 429: "rate_limited", 404: "not_found", 405: "method_not_allowed", 422: "invalid_input", 500: "internal", 503: "upstream_unavailable"}


class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str, retryable: bool | None = None,
                 headers: dict[str, str] | None = None):
        super().__init__(status_code, message, headers=headers)
        self.code = code
        self.retryable = code in RETRYABLE if retryable is None else retryable


def from_data_error(e: DataError) -> ApiError:
    """Not found / no financials are permanent (404); upstream outages are retryable (503)."""
    status = 404 if isinstance(e, (TickerNotFound, NoFinancials)) else 503
    return ApiError(status, e.code, f"{e.code}: {e.message}")


def _body(detail: object, code: str, message: str, retryable: bool) -> dict:
    return {"detail": detail, "code": code, "message": message, "retryable": retryable}


async def _http_handler(request: Request, exc: HTTPException) -> JSONResponse:
    code = getattr(exc, "code", None) or _BY_STATUS.get(exc.status_code, "error")
    retryable = getattr(exc, "retryable", None)
    if retryable is None:
        retryable = exc.status_code >= 500
    msg = exc.detail if isinstance(exc.detail, str) else code
    return JSONResponse(_body(exc.detail, code, msg, retryable), status_code=exc.status_code, headers=getattr(exc, "headers", None))


_DOMAIN_STATUS = {"invalid": 422, "not_found": 404, "conflict": 409, "rate_limited": 429}


async def _domain_handler(request: Request, exc: DomainError) -> JSONResponse:
    """Services raise domain errors (no HTTP); the status comes from the error's kind."""
    if isinstance(exc, RateLimited):
        return await _http_handler(request, ApiError(429, exc.code, exc.message, retryable=True,
                                                     headers={"Retry-After": str(max(1, math.ceil(exc.retry_after)))}))
    return await _http_handler(request, ApiError(_DOMAIN_STATUS[exc.kind], exc.code, exc.message))


async def _data_handler(request: Request, exc: DataError) -> JSONResponse:
    return await _http_handler(request, from_data_error(exc))


async def _engine_unsupported_handler(request: Request, exc: EngineUnsupported) -> JSONResponse:
    """A company the engine cannot value by design: the same permanent 404 'unsupported' as the data layer's."""
    return await _http_handler(request, ApiError(404, exc.code, f"{exc.code}: {exc.message}"))


async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errs = jsonable_encoder(exc.errors())
    first = errs[0].get("msg", "invalid input") if errs else "invalid input"
    return JSONResponse(_body(errs, "validation_error", first, False), status_code=422)


async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(_body("Internal Server Error", "internal", "Internal Server Error", True), status_code=500)


def install(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _http_handler)
    app.add_exception_handler(DomainError, _domain_handler)
    app.add_exception_handler(DataError, _data_handler)
    app.add_exception_handler(EngineUnsupported, _engine_unsupported_handler)
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(Exception, _unhandled)
