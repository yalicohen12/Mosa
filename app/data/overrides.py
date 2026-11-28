# ADR 010: ticker -> CIK where company_tickers.json points at a holdco with no financials.
CIK_OVERRIDES = {"XOM": 34088}

# Tickers whose AvailableForSaleSecuritiesDebtSecurities is held apart from cash and short-term securities, checked by hand.
# No general rule exists: for most filers the same tag overlaps them (NFLX: money-market funds), so adding it double counts.
DEBT_SECURITIES_OUTSIDE_CASH = {"AMZN"}  # AMZN 10-Q 2026-09-30: $146B beside $114B of cash and marketable securities
