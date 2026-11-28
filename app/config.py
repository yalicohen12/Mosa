"""Configuration facade. Values come from the typed `Settings` (app/core/settings.py, #39); these module attributes keep
older call sites working and are what tests monkeypatch (e.g. `config.DATA_DIR`)."""
import os

from app.core.settings import _EMAIL, get_settings

_s = get_settings()
DATA_DIR = _s.data_dir
# Host header allowlist (blocks DNS-rebinding pages from driving the unauthenticated API). Comma-separated; "*" allows any.
ALLOWED_HOSTS = _s.allowed_host_list
ENGINE_VERSION = _s.version  # stored on every snapshot; set MOSA_VERSION to a release tag or git sha in deploys
NORMALIZER_VERSION = 27  # 27: non-traded investments in the bridge; 16: preferred, equity-method stakes, pensions (#85); 17: anti-dilutive securities excluded from EPS; 18: split-adjusted history (#293); 19: debt_missing flag (#290); 20: LongTermNotesPayable and combined debt fallbacks; 21: last-resort revenue tags (#265); 22: carry forward debt lines a 10-Q omits; 23: per-cell filing sources (#107); 24: long_history (revenue, EBIT for every fiscal year) for stress tests; 25: receivables, net PP&E, retained earnings, SG&A for quality scores (#105); 26: fallback flag, preferred and equity-method sources (#107)


def sec_user_agent() -> str:
    """EDGAR requires an identifying UA. The process environment wins (so it can change at runtime), then `.env`.
    Fail with a clear message if it is unset or has no contact email (no personal default)."""
    ua = (os.environ.get("SEC_USER_AGENT") or "").strip() or get_settings().sec_user_agent
    if not ua:
        raise RuntimeError("Set SEC_USER_AGENT to a name and email, e.g. 'Mosa Jane Doe jane@example.com' "
                           "(in the environment or a gitignored .env); SEC EDGAR requires it.")
    if not _EMAIL.search(ua):
        raise RuntimeError("SEC_USER_AGENT must contain a contact email, e.g. 'Mosa Jane Doe jane@example.com'.")
    return ua


def sec_user_agent_configured() -> bool:
    try:
        sec_user_agent()
    except RuntimeError:
        return False
    return True
