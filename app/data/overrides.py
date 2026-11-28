from datetime import date

# ADR 010: ticker -> CIK where company_tickers.json points at a holdco with no financials.
CIK_OVERRIDES = {"XOM": 34088}

# Tickers whose AvailableForSaleSecuritiesDebtSecurities is held apart from cash and short-term securities, checked by hand,
# with the first period end the check holds for: the same tag can mean something else in older filings.
# No general rule exists: for most filers the same tag overlaps them (NFLX: money-market funds), so adding it double counts.
# AMZN: from 2025-09-30 the tag is a separate pool ($146B at 2026-09-30); in 2017-18 it was inside cash and securities
DEBT_SECURITIES_OUTSIDE_CASH = {"AMZN": date(2025, 9, 30)}
