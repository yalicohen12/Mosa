"""Data-quality notes are grouped per flag code, not repeated per period."""
from datetime import date

from app.data.models import Flag
from app.services.company_context import flag_notes


def _rescaled(d: str, v: int) -> Flag:
    return Flag(code="shares_unit_rescaled", severity="warn", field="diluted_shares", period=date.fromisoformat(d),
                message=f"diluted shares {v} look like units of 1e+06; rescaled using the cover-page count")


def test_per_period_flags_collapse_to_one_note_with_latest_message():
    flags = [_rescaled("2025-12-31", 4306), _rescaled("2026-06-30", 4327), _rescaled("2026-03-31", 4320)]
    notes = flag_notes(flags, "fcff")
    assert len(notes) == 1
    n = notes[0]
    assert n["field"] == "diluted_shares" and "4327" in n["msg"]
    assert "same in 3 periods, 2025-12-31 to 2026-06-30" in n["msg"]


def test_auto_corrected_units_are_info_and_others_keep_severity_and_filters():
    flags = [_rescaled("2026-06-30", 4327),
             Flag(code="debt_missing", severity="critical", field="total_debt", message="no debt"),
             Flag(code="tag_fallback", severity="info", field="revenue", message="revenue:Revenues"),
             Flag(code="quarter_gap", severity="warn", message="gap"),
             Flag(code="da_components", severity="info", field="da", message="D&A = parts")]
    notes = {n["field"]: n for n in flag_notes(flags, "fcff")}
    assert notes["diluted_shares"]["severity"] == "info"
    assert notes["total_debt"]["severity"] == "critical"
    assert set(notes) == {"diluted_shares", "total_debt"}  # info flags and quarter gaps stay out, as before
