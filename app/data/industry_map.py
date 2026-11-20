"""Company -> Damodaran industry. Explicit tables only; unmatched -> None (never guess).

Keys are Yahoo `industry` display strings (all 145 in yfinance's SECTOR_INDUSTY_MAPPING, plus the " - " spelling Yahoo
returns in quote metadata), normalised by `_norm`. Values must be names in DATA_DIR/damodaran/industry.csv
(tests/test_industry_map.py enforces this). Deliberately unmapped (no clean Damodaran home): Agricultural Inputs,
Shell Companies, REIT - Mortgage, Mortgage Finance, Security & Protection Services, Personal Services,
Infrastructure Operations, Luxury Goods, Diagnostics & Research, Specialty Business Services, Metal Fabrication,
Tools & Accessories, Industrial Distribution, Electronics & Computer Distribution, Textile Manufacturing.
"""
from app.data.models import IndustryRow

YAHOO_TO_DAMODARAN = {
    # Basic materials
    "Aluminum": "Metals & Mining", "Building Materials": "Building Materials", "Chemicals": "Chemical (Basic)",
    "Coking Coal": "Coal & Related Energy", "Copper": "Metals & Mining", "Gold": "Precious Metals",
    "Lumber & Wood Production": "Paper/Forest Products", "Other Industrial Metals & Mining": "Metals & Mining",
    "Other Precious Metals & Mining": "Precious Metals", "Paper & Paper Products": "Paper/Forest Products",
    "Silver": "Precious Metals", "Specialty Chemicals": "Chemical (Specialty)", "Steel": "Steel",
    # Communication services
    "Advertising Agencies": "Advertising", "Broadcasting": "Broadcasting", "Electronic Gaming & Multimedia": "Software (Entertainment)",
    "Entertainment": "Entertainment", "Internet Content & Information": "Software (Internet)", "Publishing": "Publishing & Newspapers",
    "Telecom Services": "Telecom. Services",
    # Consumer cyclical
    "Apparel Manufacturing": "Apparel", "Apparel Retail": "Retail (Special Lines)", "Auto & Truck Dealerships": "Retail (Automotive)",
    "Auto Manufacturers": "Auto & Truck", "Auto Parts": "Auto Parts", "Department Stores": "Retail (General)",
    "Footwear & Accessories": "Shoe", "Furnishings, Fixtures & Appliances": "Furn/Home Furnishings", "Gambling": "Hotel/Gaming",
    "Home Improvement Retail": "Retail (Building Supply)", "Internet Retail": "Retail (General)", "Leisure": "Recreation",
    "Lodging": "Hotel/Gaming", "Packaging & Containers": "Packaging & Container", "Recreational Vehicles": "Recreation",
    "Residential Construction": "Homebuilding", "Resorts & Casinos": "Hotel/Gaming", "Restaurants": "Restaurant/Dining",
    "Specialty Retail": "Retail (Special Lines)", "Travel Services": "Hotel/Gaming",
    # Consumer defensive
    "Beverages - Brewers": "Beverage (Alcoholic)", "Beverages - Non-Alcoholic": "Beverage (Soft)",
    "Beverages - Wineries & Distilleries": "Beverage (Alcoholic)", "Confectioners": "Food Processing",
    "Discount Stores": "Retail (General)", "Education & Training Services": "Education", "Farm Products": "Farming/Agriculture",
    "Food Distribution": "Food Wholesalers", "Grocery Stores": "Retail (Grocery and Food)",
    "Household & Personal Products": "Household Products", "Packaged Foods": "Food Processing", "Tobacco": "Tobacco",
    # Energy
    "Oil & Gas Drilling": "Oilfield Svcs/Equip.", "Oil & Gas E&P": "Oil/Gas (Production and Exploration)",
    "Oil & Gas Equipment & Services": "Oilfield Svcs/Equip.", "Oil & Gas Integrated": "Oil/Gas (Integrated)",
    "Oil & Gas Midstream": "Oil/Gas Distribution", "Oil & Gas Refining & Marketing": "Oil/Gas (Integrated)",
    "Thermal Coal": "Coal & Related Energy", "Uranium": "Coal & Related Energy",
    # Financial services
    "Asset Management": "Investments & Asset Management", "Banks - Diversified": "Bank (Money Center)",
    "Banks - Regional": "Banks (Regional)", "Capital Markets": "Brokerage & Investment Banking",
    "Credit Services": "Financial Svcs. (Non-bank & Insurance)", "Financial Conglomerates": "Financial Svcs. (Non-bank & Insurance)",
    "Financial Data & Stock Exchanges": "Information Services", "Insurance Brokers": "Insurance (General)",
    "Insurance - Diversified": "Insurance (General)", "Insurance - Life": "Insurance (Life)",
    "Insurance - Property & Casualty": "Insurance (Prop/Cas.)", "Insurance - Reinsurance": "Reinsurance",
    "Insurance - Specialty": "Insurance (Prop/Cas.)",
    # Healthcare
    "Biotechnology": "Drugs (Biotechnology)", "Drug Manufacturers - General": "Drugs (Pharmaceutical)",
    "Drug Manufacturers - Specialty & Generic": "Drugs (Pharmaceutical)", "Health Information Services": "Heathcare Information and Technology",
    "Healthcare Plans": "Healthcare Support Services", "Medical Care Facilities": "Hospitals/Healthcare Facilities",
    "Medical Devices": "Healthcare Products", "Medical Distribution": "Healthcare Support Services",
    "Medical Instruments & Supplies": "Healthcare Products", "Pharmaceutical Retailers": "Retail (Grocery and Food)",
    # Industrials
    "Aerospace & Defense": "Aerospace/Defense", "Airlines": "Air Transport", "Airports & Air Services": "Transportation",
    "Building Products & Equipment": "Construction Supplies", "Business Equipment & Supplies": "Office Equipment & Services",
    "Conglomerates": "Diversified", "Consulting Services": "Business & Consumer Services",
    "Electrical Equipment & Parts": "Electrical Equipment", "Engineering & Construction": "Engineering/Construction",
    "Farm & Heavy Construction Machinery": "Machinery", "Integrated Freight & Logistics": "Transportation",
    "Marine Shipping": "Shipbuilding & Marine", "Pollution & Treatment Controls": "Environmental & Waste Services",
    "Railroads": "Transportation (Railroads)", "Rental & Leasing Services": "Business & Consumer Services",
    "Specialty Industrial Machinery": "Machinery", "Staffing & Employment Services": "Business & Consumer Services",
    "Trucking": "Trucking", "Waste Management": "Environmental & Waste Services",
    # Real estate
    "REIT - Diversified": "R.E.I.T.", "REIT - Healthcare Facilities": "R.E.I.T.", "REIT - Hotel & Motel": "R.E.I.T.",
    "REIT - Industrial": "R.E.I.T.", "REIT - Office": "R.E.I.T.", "REIT - Residential": "R.E.I.T.",
    "REIT - Retail": "Retail (REITs)", "REIT - Specialty": "R.E.I.T.", "Real Estate Services": "Real Estate (Operations & Services)",
    "Real Estate - Development": "Real Estate (Development)", "Real Estate - Diversified": "Real Estate (General/Diversified)",
    # Technology
    "Communication Equipment": "Telecom. Equipment", "Computer Hardware": "Computers/Peripherals",
    "Consumer Electronics": "Electronics (Consumer & Office)", "Electronic Components": "Electronics (General)",
    "Information Technology Services": "Computer Services", "Scientific & Technical Instruments": "Electronics (General)",
    "Semiconductor Equipment & Materials": "Semiconductor Equip", "Semiconductors": "Semiconductor",
    "Software - Application": "Software (System & Application)", "Software - Infrastructure": "Software (System & Application)",
    "Solar": "Green & Renewable Energy",
    # Utilities
    "Utilities - Diversified": "Utility (General)", "Utilities - Independent Power Producers": "Power",
    "Utilities - Regulated Electric": "Utility (General)", "Utilities - Regulated Gas": "Utility (General)",
    "Utilities - Regulated Water": "Utility (Water)", "Utilities - Renewable": "Green & Renewable Energy",
}

# SIC fallback when Yahoo has no (or an unmapped) industry: (lo, hi, name), first match wins (narrow ranges first); only clear fits.
SIC_RANGES = [
    (1040, 1044, "Precious Metals"), (1000, 1099, "Metals & Mining"), (1220, 1221, "Coal & Related Energy"),
    (1311, 1311, "Oil/Gas (Production and Exploration)"), (1381, 1389, "Oilfield Svcs/Equip."), (1520, 1531, "Homebuilding"),
    (2100, 2111, "Tobacco"), (2000, 2099, "Food Processing"), (2080, 2084, "Beverage (Alcoholic)"), (2086, 2086, "Beverage (Soft)"),
    (2834, 2835, "Drugs (Pharmaceutical)"), (2836, 2836, "Drugs (Biotechnology)"), (2844, 2844, "Household Products"),
    (2911, 2911, "Oil/Gas (Integrated)"), (3310, 3317, "Steel"), (3559, 3559, "Semiconductor Equip"),
    (3570, 3579, "Computers/Peripherals"), (3661, 3669, "Telecom. Equipment"), (3674, 3674, "Semiconductor"),
    (3711, 3711, "Auto & Truck"), (3714, 3714, "Auto Parts"), (3720, 3729, "Aerospace/Defense"),
    (3760, 3769, "Aerospace/Defense"), (3812, 3812, "Aerospace/Defense"), (3841, 3851, "Healthcare Products"),
    (4011, 4013, "Transportation (Railroads)"), (4210, 4213, "Trucking"), (4512, 4522, "Air Transport"),
    (4812, 4813, "Telecom. Services"), (4832, 4841, "Broadcasting"), (4941, 4941, "Utility (Water)"),
    (4911, 4931, "Utility (General)"), (4953, 4955, "Environmental & Waste Services"),
    (5200, 5231, "Retail (Building Supply)"), (5311, 5399, "Retail (General)"), (5411, 5411, "Retail (Grocery and Food)"),
    (5812, 5812, "Restaurant/Dining"), (6021, 6022, "Banks (Regional)"), (6311, 6311, "Insurance (Life)"),
    (6331, 6331, "Insurance (Prop/Cas.)"), (6798, 6798, "R.E.I.T."), (7372, 7372, "Software (System & Application)"),
    (7370, 7379, "Computer Services"),
]
# ponytail: SIC ranges are coarse (4911 mixes IPPs and utilities); the explicit Yahoo table wins whenever Yahoo has the industry.


def _norm(s: str) -> str:
    """Yahoo spells 'Banks—Regional' in the screener lists and 'Banks - Regional' in quote metadata."""
    return "".join(s.replace("—", "-").lower().split())


_YAHOO = {_norm(k): v for k, v in YAHOO_TO_DAMODARAN.items()}


def damodaran_industry(yahoo_industry: str | None, sic: int | None = None) -> str | None:
    """Yahoo industry string (preferred) or SIC code -> Damodaran industry name, else None."""
    if yahoo_industry and (n := _YAHOO.get(_norm(yahoo_industry))):
        return n
    if sic is not None:
        for lo, hi, n in SIC_RANGES:
            if lo <= sic <= hi:
                return n
    return None


def industry_row(table: dict[str, IndustryRow], yahoo_industry: str | None, sic: int | None = None) -> IndustryRow | None:
    n = damodaran_industry(yahoo_industry, sic)
    return table.get(n) if n else None
