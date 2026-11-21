"""Refresh DATA_DIR/damodaran/{erp,industry}.csv from Damodaran's published tables (run about once a year, each January).

    pip install xlrd openpyxl     # only for this script (not an app dependency)
    python scripts/fetch_damodaran.py
    python scripts/fetch_damodaran.py --history   # also erp_history.csv (every year) for the point-in-time backtest

Sources (pages.stern.nyu.edu/~adamodar/pc/datasets/): histimpl.xlsx (implied ERP), betas.xls, margin.xls, vebitda.xls, pedata.xls.
Columns used: Implied ERP (FCFE); unlevered beta corrected for cash; pre-tax lease-adjusted operating margin; EV/EBITDA and trailing PE
(positive-earnings firms only).
"""
import io
import sys
import urllib.request
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
BASE = "https://pages.stern.nyu.edu/~adamodar/pc/datasets/"
UA = {"User-Agent": "Mozilla/5.0"}


def get(name: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(BASE + name, headers=UA), timeout=60) as r:
        return r.read()


def industry_table(name: str, cols: dict[str, str], sheet="Industry Averages") -> pd.DataFrame:
    raw = pd.read_excel(io.BytesIO(get(name)), sheet_name=sheet, header=None)
    hdr = next(i for i in range(len(raw)) if str(raw.iloc[i, 0]).strip() == "Industry Name")
    df = raw.iloc[hdr + 1:].copy()
    df.columns = [str(c).strip() for c in raw.iloc[hdr]]
    df = df[df["Industry Name"].notna()]
    df["industry"] = df["Industry Name"].astype(str).str.strip()
    out = df[["industry"]].copy()
    for src, dst in cols.items():
        names = [c.lower() for c in df.columns]
        i = names.index(src.lower()) if src.lower() in names else next(i for i, c in enumerate(names) if c.startswith(src.lower()))  # exact first; the first of duplicate names = positive-earnings firms
        out[dst] = pd.to_numeric(df.iloc[:, i], errors="coerce")
    return out.drop_duplicates("industry").set_index("industry")


def main(dest: Path, history: bool = False) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    h = pd.read_excel(io.BytesIO(get("histimpl.xlsx")), sheet_name=0, header=None)
    hdr = next(i for i in range(len(h)) if str(h.iloc[i, 0]).strip() == "Year")
    cols = [str(c).strip() for c in h.iloc[hdr]]
    erp_col = cols.index("Implied ERP (FCFE)")
    rows = h.iloc[hdr + 1:]
    rows = rows[pd.to_numeric(rows.iloc[:, 0], errors="coerce").notna() & pd.to_numeric(rows.iloc[:, erp_col], errors="coerce").notna()]
    if history:  # one row per year; the year-end value counts as published 1 Jan of the next year (no look-ahead)
        lines = [f"{int(float(r.iloc[0])) + 1},{float(r.iloc[erp_col]):.4f}" for _, r in rows.iterrows()]
        (dest / "erp_history.csv").write_text("year,erp\n" + "\n".join(lines) + "\n")
    last = rows.iloc[-1]
    year_end, erp = int(float(last.iloc[0])), float(last.iloc[erp_col])
    (dest / "erp.csv").write_text(f"year,erp\n{year_end + 1},{erp:.4f}\n")  # year-end value is "published" 1 Jan the next year
    ind = industry_table("betas.xls", {"Unlevered beta corrected": "unlevered_beta"})
    ind = ind.join(industry_table("margin.xls", {"Pre-tax Lease adjusted": "operating_margin"}), how="left")
    ind = ind.join(industry_table("vebitda.xls", {"EV/EBITDA": "ev_ebitda"}), how="left")
    ind = ind.join(industry_table("pedata.xls", {"Trailing PE": "pe"}), how="left")
    ind[["unlevered_beta", "operating_margin", "ev_ebitda", "pe"]].round(4).to_csv(dest / "industry.csv")
    print(f"erp {erp:.4f} (year-end {year_end}); {len(ind)} industries -> {dest}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--history"]
    main(Path(args[0]) if args else Path(__file__).resolve().parent.parent / "data" / "damodaran", history="--history" in sys.argv)
