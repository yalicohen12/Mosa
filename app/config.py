import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
FRED_API_KEY = os.environ.get("FRED_API_KEY")  # optional; the CSV endpoint needs no key
NORMALIZER_VERSION = 14  # 12 (reliability routing/10-K row preference) + 13 (derived EBIT) merged


def sec_user_agent() -> str:
    """EDGAR requires an identifying UA. Fail fast with a clear message if unset (no personal default)."""
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise RuntimeError("Set SEC_USER_AGENT (e.g. 'my-valuation-tool you@example.com'); SEC EDGAR requires it.")
    return ua
