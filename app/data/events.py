"""Filing events (#102): 8-K red-flag items from the submissions index, and restated XBRL values from company facts.

Severity follows how often an item is routine. In 400 cached large caps since 2024, item 5.02 (officer/director changes)
appeared ~1,450 times and 1.01 (material agreements) ~940, so they are amber context, not alarms. The red items are
rare and almost always matter to a margin-of-safety investor: 4.02 non-reliance on prior financials, 4.01 auditor
change, 3.01 delisting notice, 2.06 material impairment, 2.04 accelerated obligations, 1.03 bankruptcy, 1.05 material
cybersecurity incident.

A "restatement" here is a later filing reporting a different value (> 0.5%) for the same concept and period. Most
of those are recasts (discontinued operations, segment changes), not error corrections, so they are amber; a true
error correction also shows up as an 8-K item 4.02, which is red.
"""
from __future__ import annotations

from datetime import date, timedelta

from pydantic import BaseModel

RED: dict[str, str] = {
    "4.02": "Non-reliance on previously issued financial statements",
    "4.01": "Change in the company's auditor",
    "3.01": "Delisting notice, listing-standard failure or transfer of listing",
    "2.06": "Material impairment",
    "2.04": "Triggering event that accelerates a financial obligation",
    "1.03": "Bankruptcy or receivership",
    "1.05": "Material cybersecurity incident",
}
AMBER: dict[str, str] = {
    "5.02": "Departure or appointment of directors or officers",
    "1.01": "Entry into a material agreement",
    "1.02": "Termination of a material agreement",
    "2.01": "Completed acquisition or disposition of assets",
    "2.03": "New direct financial obligation",
    "2.05": "Exit or restructuring costs",
    "5.01": "Change in control",
}
RESTATE_TAGS = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "OperatingIncomeLoss", "NetIncomeLoss",
                "NetCashProvidedByUsedInOperatingActivities", "Assets", "StockholdersEquity")
RESTATE_MIN = 0.005
FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}


class Event(BaseModel):
    filed: date
    kind: str                # "8-K" | "restatement"
    severity: str            # "red" | "amber"
    code: str                # 8-K item ("4.02") or the restated concept
    title: str
    accn: str
    url: str
    change: float | None = None  # restatements: (restated - first reported) / |first reported|


def archive_url(cik: int, accn: str, doc: str = "") -> str:
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}"
    return f"{base}/{doc}" if doc else f"{base}/{accn}-index.htm"


def parse_8k(submissions: dict, cik: int, since: date) -> list[Event]:
    """Red and amber 8-K items filed on or after `since`, newest first (one event per item per filing)."""
    r = submissions.get("filings", {}).get("recent", {})
    out: list[Event] = []
    cols = zip(r.get("form", []), r.get("filingDate", []), r.get("accessionNumber", []), r.get("items", []),
               r.get("primaryDocument", []))
    for form, fd, accn, items, doc in cols:
        if not form.startswith("8-K") or not fd or date.fromisoformat(fd) < since:
            continue
        for item in dict.fromkeys(i.strip() for i in (items or "").split(",") if i.strip()):
            sev = "red" if item in RED else "amber" if item in AMBER else None
            if sev:
                out.append(Event(filed=date.fromisoformat(fd), kind="8-K", severity=sev, code=item,
                                 title=f"{form} item {item}: {(RED | AMBER)[item]}", accn=accn, url=archive_url(cik, accn, doc)))
    return sorted(out, key=lambda e: (e.filed, e.severity == "red"), reverse=True)


def restatements(facts: dict, cik: int, since: date) -> list[Event]:
    """Later 10-K/10-Q values for the same (concept, period) that differ from the first reported value by > 0.5%,
    filed on or after `since`. One event per concept and restating filing, newest first."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    seen: dict[tuple[str, str], Event] = {}
    for tag in RESTATE_TAGS:
        by: dict[tuple, list[dict]] = {}
        for x in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if x.get("form") in FORMS and x.get("val") is not None:
                by.setdefault((x.get("start"), x["end"]), []).append(x)
        for (_, end), rows in by.items():
            rows.sort(key=lambda x: x["filed"])
            first = rows[0]
            for x in rows[1:]:
                base = abs(first["val"]) or 1.0
                if abs(x["val"] - first["val"]) / base > RESTATE_MIN and date.fromisoformat(x["filed"]) >= since:
                    key = (tag, x["accn"])
                    if key not in seen:
                        pct = (x["val"] - first["val"]) / base
                        seen[key] = Event(filed=date.fromisoformat(x["filed"]), kind="restatement", severity="amber", code=tag,
                                          title=f"{tag} for the period ended {end} restated by {pct:+.1%} in {x['form']} "
                                                f"(first reported {first['filed']})",
                                          accn=x["accn"], url=archive_url(cik, x["accn"]), change=round(pct, 6))
                    break
    return sorted(seen.values(), key=lambda e: e.filed, reverse=True)


def get_events(ticker: str, today: date | None = None) -> list[Event]:
    """Events for a ticker from the cached submissions index (7 days) and company facts (24 h)."""
    from app.data import edgar  # local import: keeps the parsers above free of I/O for tests and other callers
    cik, _ = edgar.resolve_ticker(ticker.upper())
    return company_events(edgar.fetch_submissions(cik), edgar.fetch_companyfacts(cik), cik, today)


def company_events(submissions: dict, facts: dict, cik: int, today: date | None = None, years: int = 3) -> list[Event]:
    since = (today or date.today()) - timedelta(days=365 * years)
    return sorted(parse_8k(submissions, cik, since) + restatements(facts, cik, since),
                  key=lambda e: (e.filed, e.severity == "red"), reverse=True)
