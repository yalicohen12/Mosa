"""Domain errors raised by services (ADR 019). Transport-agnostic: the API layer maps `kind` to an HTTP status in one place
(app/api/errors.py), so services never import FastAPI."""
from typing import Literal

Kind = Literal["invalid", "not_found", "conflict", "rate_limited"]


class DomainError(Exception):
    kind: Kind = "invalid"

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class InvalidData(DomainError):
    """The company's data cannot be valued (e.g. no revenue or share count)."""

    def __init__(self, message: str):
        super().__init__("invalid_data", message)


class CompanyUnsupported(DomainError):
    """The company is known but its model is not supported (sector, foreign filer, too little data)."""

    def __init__(self, reason: str):
        super().__init__("unsupported", reason)


class InvalidInput(DomainError):
    """The request is well-formed but not usable for this company (wrong model's assumptions, singular correlations)."""

    def __init__(self, message: str, code: str = "invalid_input"):
        super().__init__(code, message)


class RateLimited(DomainError):
    """Too many requests from this client (compute) or too many new companies at once (upstream fetches)."""
    kind: Kind = "rate_limited"

    def __init__(self, message: str, retry_after: float):
        super().__init__("rate_limited", message)
        self.retry_after = retry_after
