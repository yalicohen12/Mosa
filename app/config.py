import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
FRED_API_KEY = os.environ.get("FRED_API_KEY")  # optional; the CSV endpoint needs no key
# Host header allowlist (blocks DNS-rebinding pages from driving the unauthenticated API). Comma-separated; "*" allows any.
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("MOSA_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
ENGINE_VERSION = os.environ.get("MOSA_VERSION", "dev")  # stored on every snapshot; set to a release tag or git sha in deploys
NORMALIZER_VERSION = 25  # 16: preferred, equity-method stakes, pensions (#85); 17: anti-dilutive securities excluded from EPS; 18: split-adjusted history (#293); 19: debt_missing flag (#290); 20: LongTermNotesPayable and combined debt fallbacks; 21: last-resort revenue tags (#265); 22: carry forward debt lines a 10-Q omits; 23: per-cell filing sources (#107); 24: long_history (revenue, EBIT for every fiscal year) for stress tests; 25: receivables, net PP&E, retained earnings, SG&A for quality scores (#105)


def sec_user_agent() -> str:
    """EDGAR requires an identifying UA. Fail fast with a clear message if unset (no personal default)."""
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise RuntimeError("Set SEC_USER_AGENT (e.g. 'my-valuation-tool you@example.com'); SEC EDGAR requires it.")
    return ua
