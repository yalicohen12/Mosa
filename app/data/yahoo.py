"""All Yahoo Finance (yfinance) calls go through `call`: the shared 2 req/s bucket and backoff on rate limiting (ADR 022)."""
from collections.abc import Callable
from typing import TypeVar

from yfinance.exceptions import YFRateLimitError

from app.core import ratelimit
from app.data.errors import PriceUnavailable

T = TypeVar("T")


def call(fn: Callable[[], T], *, tries: int = 3) -> T:
    def once() -> T:
        try:
            return fn()
        except YFRateLimitError as e:
            raise ratelimit.Retryable(str(e) or "rate limited") from e
    try:
        return ratelimit.call_with_backoff(ratelimit.YAHOO, once, tries=tries, base=2.0)
    except ratelimit.Retryable as e:
        raise PriceUnavailable(f"Yahoo Finance rate limit: {e}") from e
