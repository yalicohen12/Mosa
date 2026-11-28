"""Shared request parameter types (#36): validated before any service or data-layer call."""
from typing import Annotated

from fastapi import Path
from pydantic import StringConstraints

TICKER_PATTERN = r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$"  # BRK.B, BRK-B, GOOGL; at most 10 characters
Ticker = Annotated[str, Path(pattern=TICKER_PATTERN)]
TickerItem = Annotated[str, StringConstraints(pattern=TICKER_PATTERN)]  # the same rule inside request bodies
