import csv
from pathlib import Path

from app.data.industry_map import SIC_RANGES, YAHOO_TO_DAMODARAN, damodaran_industry

NAMES = {r["industry"] for r in csv.DictReader((Path(__file__).parent / "damodaran_industry.csv").open())}


def test_every_mapped_name_exists_in_csv():
    used = set(YAHOO_TO_DAMODARAN.values()) | {n for _, _, n in SIC_RANGES}
    assert not used - NAMES


def test_lookup():
    assert damodaran_industry("Semiconductors") == "Semiconductor"
    assert damodaran_industry("Banks—Regional") == "Banks (Regional)"  # screener spelling
    assert damodaran_industry("Oil & Gas Integrated") == "Oil/Gas (Integrated)"
    assert damodaran_industry(None, 3674) == "Semiconductor"
    assert damodaran_industry("Shell Companies", 9999) is None and damodaran_industry(None) is None


def test_covers_yfinance_industries():  # offline constant shipped with yfinance
    from yfinance.const import SECTOR_INDUSTY_MAPPING as M
    miss = {i for v in M.values() for i in v if damodaran_industry(i) is None}
    assert len(miss) <= 16, miss
