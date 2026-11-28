"""DCF as a formula-driven Excel workbook (#117). Pure: inputs in, .xlsx bytes out; no I/O, no FastAPI.

The workbook reproduces `app.engine.dcf` with live formulas, so a user can change any blue input cell and Excel (or
LibreOffice) recomputes the forecast, terminal value, bridge and value per share. Sheets:
- Inputs: company base figures and every assumption, each a named range (RevTTM, WACC, TermG, ...); names never look like cell references (G1 would be cell G1).
- Forecast: one column per forecast year; every cell is a formula over Inputs. The horizon is fixed by the export
  (one column per year); a custom growth path is a row of inputs.
- Valuation: terminal year, terminal value (Gordon or exit multiple), EV-to-equity bridge, value per share.
- Provenance: where the numbers come from, versions, and the not-investment-advice notice.
Formula functions are limited to IF, OR, AND, MAX, MIN, SUM, ISBLANK, NA so the file opens anywhere."""
from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.worksheet import Worksheet

from app.engine.inputs import BaseInputs
from app.engine.schemas import MIN_SPREAD, Assumptions

INPUT_FONT = Font(color="1F4E99")  # blue = input, black = formula (the usual modelling convention)
HEAD = Font(bold=True)
INPUT_FILL = PatternFill("solid", fgColor="EEF3FB")
PCT, NUM, USD, MULT = "0.00%", "#,##0.0;(#,##0.0)", "$#,##0.00", '0.0"x"'
DISCLAIMER = ("Not investment advice. Mosa is an educational and analytical tool. Results depend on assumptions you choose "
              "or accept and on data that may be incomplete, delayed or wrong. Values are estimates, not price targets.")


@dataclass(frozen=True)
class ExportMeta:
    ticker: str
    name: str | None
    as_of: str
    engine_version: str
    data_lines: Sequence[tuple[str, str]]       # (label, value) rows describing the data version / latest filing
    provenance: Sequence[tuple[str, str]]       # (assumption, where its default came from)
    filings: Sequence[tuple[str, str, str | None]] = ()  # (input, "XBRL tag, form, filed, accession", EDGAR link) (#107)


class _Sheet:
    """Writes label/value rows and registers each value cell as a workbook-level name."""

    def __init__(self, wb: Workbook, ws: Worksheet):
        self.wb, self.ws, self.row = wb, ws, 1

    def title(self, text: str) -> None:
        self.ws.cell(self.row, 1, text).font = HEAD
        self.row += 1

    def skip(self) -> None:
        self.row += 1

    def put(self, label: str, name: str | None, value: float | int | str | None, fmt: str | None = None, *, is_input: bool = False,
            note: str = "") -> str:
        ws, r = self.ws, self.row
        ws.cell(r, 1, label)
        c = ws.cell(r, 2, value)
        if fmt:
            c.number_format = fmt
        if is_input:
            c.font, c.fill = INPUT_FONT, INPUT_FILL
        if note:
            ws.cell(r, 3, note).font = Font(italic=True, color="666666")
        ref = f"'{ws.title}'!$B${r}"
        if name:
            self.wb.defined_names[name] = DefinedName(name, attr_text=ref)
        self.row += 1
        return f"$B${r}"


def build_workbook(base: BaseInputs, a: Assumptions, meta: ExportMeta) -> bytes:
    wb = Workbook()
    ins = wb.active
    ins.title = "Inputs"
    _inputs(wb, ins, base, a)
    fc = wb.create_sheet("Forecast")
    last_col = _forecast(fc, a)
    val = wb.create_sheet("Valuation")
    _valuation(wb, val, a, last_col)
    _provenance(wb.create_sheet("Provenance"), meta)
    for ws, widths in ((ins, (34, 16, 60)), (val, (40, 18, 60))):
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
    fc.column_dimensions["A"].width = 26
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _inputs(wb: Workbook, ws: Worksheet, b: BaseInputs, a: Assumptions) -> None:
    s = _Sheet(wb, ws)
    s.title(f"{b.ticker}: inputs (USD millions, shares in millions; blue cells are inputs)")
    s.skip()
    s.title("Company (latest filings)")
    s.put("Revenue, trailing twelve months", "RevTTM", b.revenue_ttm, NUM, is_input=True)
    s.put("Diluted shares", "Shares", b.diluted_shares, NUM, is_input=True)
    s.put("Debt", "Debt", b.debt, NUM, is_input=True)
    s.put("Lease liabilities", "Leases", b.leases, NUM, is_input=True)
    s.put("Minority interests", "Minorities", b.minorities, NUM, is_input=True)
    s.put("Preferred stock", "Preferred", b.preferred, NUM, is_input=True)
    s.put("Cash and investments", "Cash", b.cash, NUM, is_input=True)
    s.put("Investments and equity-method stakes", "EquityInv", b.equity_investments, NUM, is_input=True,
          note="non-traded investments after 21% tax")
    s.put("Pension and retiree-medical deficit (pre-tax)", "Pension", b.pension_deficit, NUM, is_input=True, note="deducted after tax")
    s.put("Share price", "Price", b.price, USD, is_input=True)
    s.skip()
    s.title("Assumptions")
    s.put("Forecast horizon (years)", "Horizon", a.horizon_years, "0", note="fixed by the export: one Forecast column per year")
    s.put("Revenue growth, year 1", "GrowthY1", a.revenue_growth_y1, PCT, is_input=True)
    s.put("Revenue growth, final year", "GrowthEnd", a.terminal_growth if a.revenue_growth_end is None else a.revenue_growth_end, PCT,
          is_input=True, note="fades linearly from year 1 after the hold period")
    s.put("Years growth holds at year 1", "Hold", a.growth_hold_years, "0", is_input=True)
    s.put("Custom growth path", "UsePath", 1 if a.growth_path is not None else 0, "0", is_input=True,
          note="1 = use the per-year growth row on the Forecast sheet")
    s.put("EBIT margin, start", "MStart", a.ebit_margin_start, PCT, is_input=True)
    s.put("EBIT margin, target", "MTarget", a.ebit_margin_target, PCT, is_input=True)
    s.put("Years to reach target margin", "Converge", a.margin_converge_years, "0", is_input=True)
    s.put("Tax rate", "Tax", a.tax_rate, PCT, is_input=True)
    s.put("D&A % revenue, start", "DAStart", a.da_pct_rev_start, PCT, is_input=True)
    s.put("D&A % revenue, end", "DAEnd", a.da_pct_rev_end, PCT, is_input=True)
    s.put("Capex % revenue, start", "CapexStart", a.capex_pct_rev_start, PCT, is_input=True)
    s.put("Capex % revenue, end", "CapexEnd", a.capex_pct_rev_end, PCT, is_input=True)
    s.put("Change in NWC % change in revenue", "NWC", a.nwc_pct_delta_rev, PCT, is_input=True)
    s.put("Stock-based comp % revenue", "SBC", a.sbc_pct_rev, PCT, is_input=True)
    s.put("Add back stock-based comp", "SBCAdd", 1 if a.sbc_treatment == "addback" else 0, "0", is_input=True, note="1 = add back, 0 = treat as expense")
    s.put("WACC", "WACC", a.wacc, PCT, is_input=True, note="computed from the cost of equity and debt unless overridden in Mosa")
    s.put("Terminal WACC minus WACC", "WaccTDelta", a.terminal_wacc_delta, PCT, is_input=True, note="beta reverts toward 1.0 at maturity: negative above it, positive below it")
    s.put("Terminal growth", "TermG", a.terminal_growth, PCT, is_input=True)
    s.put("Terminal ROIC", "RoicT", a.terminal_roic, PCT, is_input=True, note="blank = reinvest capex >= D&A and NWC (legacy rule)")
    s.put("Exit EV/EBITDA multiple", "ExitMult", a.exit_ebitda_multiple, MULT, is_input=True)
    s.put("Terminal method", "Method", a.terminal_method, None, is_input=True, note='"gordon" or "exit_multiple"')
    s.put("Mid-year discounting", "MidYear", 1 if a.mid_year else 0, "0", is_input=True, note="1 = cash flows arrive mid-year")
    s.put("Minimum terminal WACC - growth spread", "MinSpread", MIN_SPREAD, PCT, note="below this the Gordon value is undefined (#N/A)")


ROWS = ("Year", "Growth path input", "Revenue growth", "Revenue", "EBIT margin", "EBIT", "Taxes", "NOPAT", "D&A", "Capex",
        "Change in NWC", "SBC add-back", "FCFF", "Discount period", "Discount factor", "PV of FCFF")
R = {k: i + 3 for i, k in enumerate(ROWS)}  # row 1 title, row 2 blank


def _forecast(ws: Worksheet, a: Assumptions) -> str:
    ws.cell(1, 1, "Forecast (USD millions); every cell is a formula over Inputs except the growth path row").font = HEAD
    for name, r in R.items():
        ws.cell(r, 1, name).font = HEAD if name in ("Revenue", "FCFF") else Font()
    n = a.horizon_years
    for i in range(n):
        col = get_column_letter(i + 2)
        prev = "RevTTM" if i == 0 else f"{get_column_letter(i + 1)}{R['Revenue']}"
        t = f"{col}{R['Year']}"
        rev = f"{col}{R['Revenue']}"

        def put(row: str, formula: str | float | int | None, fmt: str = NUM, *, cell_input: bool = False) -> None:
            c = ws.cell(R[row], i + 2, formula)  # noqa: B023  (called within this iteration)
            c.number_format = fmt
            if cell_input:
                c.font, c.fill = INPUT_FONT, INPUT_FILL

        put("Year", i + 1, "0")
        put("Growth path input", None if a.growth_path is None else a.growth_path[i], PCT, cell_input=True)
        put("Revenue growth", f"=IF(UsePath=1,{col}{R['Growth path input']},GrowthY1+(GrowthEnd-GrowthY1)*MAX({t}-1-Hold,0)/MAX(Horizon-1-Hold,1))", PCT)
        put("Revenue", f"={prev}*(1+{col}{R['Revenue growth']})")
        put("EBIT margin", f"=MStart+(MTarget-MStart)*MIN({t}/Converge,1)", PCT)
        put("EBIT", f"={rev}*{col}{R['EBIT margin']}")
        put("Taxes", f"=MAX({col}{R['EBIT']},0)*Tax")
        put("NOPAT", f"={col}{R['EBIT']}-{col}{R['Taxes']}")
        put("D&A", f"=(DAStart+(DAEnd-DAStart)*{t}/Horizon)*{rev}")
        put("Capex", f"=(CapexStart+(CapexEnd-CapexStart)*{t}/Horizon)*{rev}")
        put("Change in NWC", f"=NWC*({rev}-{prev})")
        put("SBC add-back", f"=IF(SBCAdd=1,SBC*{rev},0)")
        put("FCFF", f"={col}{R['NOPAT']}+{col}{R['D&A']}-{col}{R['Capex']}-{col}{R['Change in NWC']}+{col}{R['SBC add-back']}")
        put("Discount period", f"=IF(MidYear=1,{t}-0.5,{t})", "0.0")
        put("Discount factor", f"=(1+WACC)^-{col}{R['Discount period']}", "0.0000")
        put("PV of FCFF", f"={col}{R['FCFF']}*{col}{R['Discount factor']}")
        ws.column_dimensions[col].width = 13
    return get_column_letter(n + 1)


def _valuation(wb: Workbook, ws: Worksheet, a: Assumptions, last: str) -> None:
    s = _Sheet(wb, ws)
    f = "Forecast!"
    revN, ebitN, daN, marginN = (f"{f}${last}${R[k]}" for k in ("Revenue", "EBIT", "D&A", "EBIT margin"))
    s.title("Terminal year (year N+1, normalised)")
    s.put("Revenue", "RevT", f"={revN}*(1+TermG)", NUM)
    s.put("EBIT", "EbitT", f"=RevT*{marginN}", NUM)
    s.put("NOPAT", "NopatT", "=EbitT-MAX(EbitT,0)*Tax", NUM)
    s.put("FCFF, legacy rule (capex >= D&A, NWC)", "FcffLegacy",
          f"=NopatT+DAEnd*RevT-MAX(CapexEnd,DAEnd)*RevT-NWC*(RevT-{revN})+IF(SBCAdd=1,SBC*RevT,0)", NUM)
    s.put("FCFF used", "FcffT", "=IF(OR(ISBLANK(RoicT),NopatT<=0),FcffLegacy,NopatT*(1-TermG/RoicT)+IF(SBCAdd=1,SBC*RevT,0))", NUM,
          note="with a terminal ROIC, reinvestment = g / ROIC of NOPAT")
    s.skip()
    s.title("Terminal value")
    s.put("Terminal discount rate", "WaccT", "=WACC+WaccTDelta", PCT)
    s.put("Half-year adjustment", "Half", "=IF(MidYear=1,(1+WACC)^0.5,1)", "0.0000")
    s.put("Gordon terminal value", "TvGordon", "=IF(WaccT-TermG>=MinSpread,FcffT/(WaccT-TermG)*Half,NA())", NUM)
    s.put("EBITDA, year N", "EbitdaN", f"={ebitN}+{daN}", NUM)
    s.put("Exit-multiple terminal value", "TvExit", "=EbitdaN*ExitMult", NUM)
    s.put("Terminal value used", "TV", '=IF(Method="gordon",TvGordon,TvExit)', NUM)
    s.put("PV of terminal value", "PvTV", "=TV*(1+WACC)^-Horizon", NUM)
    s.skip()
    s.title("Enterprise value to equity")
    s.put("Sum of PV of FCFF", "SumPV", f"=SUM({f}$B${R['PV of FCFF']}:${last}${R['PV of FCFF']})", NUM)
    s.put("Enterprise value", "EV", "=SumPV+PvTV", NUM)
    s.put("- Debt", None, "=-Debt", NUM)
    s.put("- Lease liabilities", None, "=-Leases", NUM)
    s.put("- Minority interests", None, "=-Minorities", NUM)
    s.put("- Preferred stock", None, "=-Preferred", NUM)
    s.put("+ Cash and investments", None, "=Cash", NUM)
    s.put("+ Investments and equity-method stakes", None, "=EquityInv", NUM)
    s.put("- Pension deficit, after tax", None, "=-Pension*(1-Tax)", NUM)
    s.put("Equity value", "Equity", "=EV-Debt-Leases-Minorities-Preferred+Cash+EquityInv-Pension*(1-Tax)", NUM)
    s.put("Value per share", "VPS", "=Equity/Shares", USD)
    s.put("Upside vs price", "Upside", '=IF(ISBLANK(Price),NA(),VPS/Price-1)', PCT)
    s.put("Margin of safety (1 - price / value)", "MoS", '=IF(OR(ISBLANK(Price),VPS<=0),NA(),1-Price/VPS)', PCT)
    s.put("Terminal value share of EV", "TvShare", "=PvTV/EV", PCT)
    for r in range(1, s.row):
        if ws.cell(r, 1).value in ("Value per share", "Enterprise value", "Equity value"):
            ws.cell(r, 1).font = ws.cell(r, 2).font = HEAD


def _provenance(ws: Worksheet, m: ExportMeta) -> None:
    rows: list[tuple[str, str]] = [
        ("Company", f"{m.ticker}{f' ({m.name})' if m.name else ''}"),
        ("Exported", m.as_of),
        ("Mosa engine version", m.engine_version),
        *m.data_lines,
        ("Fundamentals", "SEC EDGAR XBRL company facts (10-K and 10-Q), normalised by Mosa"),
        ("SEC filing index", f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={m.ticker}&type=10-&dateb=&owner=include&count=40"),
        ("Prices", "Yahoo Finance, delayed, for personal use only"),
        ("Risk-free rate", "10-year Treasury (FRED DGS10)"),
        ("Industry data", "Aswath Damodaran, NYU Stern"),
        ("", ""),
        ("Where each default assumption came from", ""),
        *m.provenance,
        ("", ""),
        *((("Where each reported input came from", ""), *((k, v) for k, v, _ in m.filings), ("", "")) if m.filings else ()),
        ("Notice", DISCLAIMER),
    ]
    ws.cell(1, 1, "Provenance").font = HEAD
    links = {k: u for k, _, u in m.filings if u}
    heads = ("Where each default assumption came from", "Where each reported input came from", "Notice")
    for i, (k, v) in enumerate(rows, start=3):
        ws.cell(i, 1, k).font = HEAD if k in heads else Font()
        ws.cell(i, 2, v)
        if k in links and v:
            c = ws.cell(i, 3, "Open filing")
            c.hyperlink = links[k]
            c.style = "Hyperlink"
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 110
    ws.column_dimensions["C"].width = 14
