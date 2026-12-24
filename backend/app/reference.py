"""Market-wide reference data: risk-free rate, Damodaran industry tables, ratings.

Live pages are preferred. `reference_snapshot.json` (written by
`python -m app.reference`) is used when a page cannot be reached.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from lxml import html

from .cache import DAY, HOUR, cached
from .util import BROWSER_HEADERS, parse_number

LOG = logging.getLogger(__name__)
SNAPSHOT = Path(__file__).with_name("reference_snapshot.json")
BASE = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/"

# Yahoo industry name -> Damodaran industry name.
INDUSTRY_MAP: dict[str, str] = {
    "Advertising Agencies": "Advertising",
    "Aerospace & Defense": "Aerospace/Defense",
    "Agricultural Inputs": "Chemical (Specialty)",
    "Airlines": "Air Transport",
    "Airports & Air Services": "Air Transport",
    "Aluminum": "Metals & Mining",
    "Apparel Manufacturing": "Apparel",
    "Apparel Retail": "Retail (Special Lines)",
    "Asset Management": "Investments & Asset Management",
    "Auto Manufacturers": "Auto & Truck",
    "Auto Parts": "Auto Parts",
    "Auto & Truck Dealerships": "Retail (Automotive)",
    "Banks - Diversified": "Bank (Money Center)",
    "Banks - Regional": "Banks (Regional)",
    "Beverages - Brewers": "Beverage (Alcoholic)",
    "Beverages - Non-Alcoholic": "Beverage (Soft)",
    "Beverages - Wineries & Distilleries": "Beverage (Alcoholic)",
    "Biotechnology": "Drugs (Biotechnology)",
    "Broadcasting": "Broadcasting",
    "Building Materials": "Building Materials",
    "Building Products & Equipment": "Construction Supplies",
    "Business Equipment & Supplies": "Office Equipment & Services",
    "Capital Markets": "Brokerage & Investment Banking",
    "Chemicals": "Chemical (Diversified)",
    "Coking Coal": "Coal & Related Energy",
    "Communication Equipment": "Telecom. Equipment",
    "Computer Hardware": "Computers/Peripherals",
    "Confectioners": "Food Processing",
    "Conglomerates": "Diversified",
    "Consulting Services": "Business & Consumer Services",
    "Consumer Electronics": "Computers/Peripherals",
    "Copper": "Metals & Mining",
    "Credit Services": "Financial Svcs. (Non-bank & Insurance)",
    "Department Stores": "Retail (General)",
    "Diagnostics & Research": "Healthcare Products",
    "Discount Stores": "Retail (General)",
    "Drug Manufacturers - General": "Drugs (Pharmaceutical)",
    "Drug Manufacturers - Specialty & Generic": "Drugs (Pharmaceutical)",
    "Education & Training Services": "Education",
    "Electrical Equipment & Parts": "Electrical Equipment",
    "Electronic Components": "Electronics (General)",
    "Electronic Gaming & Multimedia": "Software (Entertainment)",
    "Electronics & Computer Distribution": "Retail (Distributors)",
    "Engineering & Construction": "Engineering/Construction",
    "Entertainment": "Entertainment",
    "Farm & Heavy Construction Machinery": "Machinery",
    "Farm Products": "Farming/Agriculture",
    "Financial Conglomerates": "Financial Svcs. (Non-bank & Insurance)",
    "Financial Data & Stock Exchanges": "Information Services",
    "Food Distribution": "Food Wholesalers",
    "Footwear & Accessories": "Shoe",
    "Furnishings, Fixtures & Appliances": "Furn/Home Furnishings",
    "Gambling": "Hotel/Gaming",
    "Gold": "Precious Metals",
    "Grocery Stores": "Retail (Grocery and Food)",
    "Health Information Services": "Heathcare Information and Technology",
    "Healthcare Plans": "Healthcare Support Services",
    "Home Improvement Retail": "Retail (Building Supply)",
    "Household & Personal Products": "Household Products",
    "Industrial Distribution": "Retail (Distributors)",
    "Information Technology Services": "Computer Services",
    "Infrastructure Operations": "Transportation",
    "Insurance - Diversified": "Insurance (General)",
    "Insurance - Life": "Insurance (Life)",
    "Insurance - Property & Casualty": "Insurance (Prop/Cas.)",
    "Insurance - Reinsurance": "Reinsurance",
    "Insurance - Specialty": "Insurance (Prop/Cas.)",
    "Insurance Brokers": "Insurance (General)",
    "Integrated Freight & Logistics": "Transportation",
    "Internet Content & Information": "Software (Internet)",
    "Internet Retail": "Retail (General)",
    "Leisure": "Recreation",
    "Lodging": "Hotel/Gaming",
    "Lumber & Wood Production": "Paper/Forest Products",
    "Luxury Goods": "Apparel",
    "Marine Shipping": "Shipbuilding & Marine",
    "Medical Care Facilities": "Hospitals/Healthcare Facilities",
    "Medical Devices": "Healthcare Products",
    "Medical Distribution": "Healthcare Support Services",
    "Medical Instruments & Supplies": "Healthcare Products",
    "Metal Fabrication": "Machinery",
    "Mortgage Finance": "Financial Svcs. (Non-bank & Insurance)",
    "Oil & Gas Drilling": "Oilfield Svcs/Equip.",
    "Oil & Gas E&P": "Oil/Gas (Production and Exploration)",
    "Oil & Gas Equipment & Services": "Oilfield Svcs/Equip.",
    "Oil & Gas Integrated": "Oil/Gas (Integrated)",
    "Oil & Gas Midstream": "Oil/Gas Distribution",
    "Oil & Gas Refining & Marketing": "Oil/Gas Distribution",
    "Other Industrial Metals & Mining": "Metals & Mining",
    "Other Precious Metals & Mining": "Precious Metals",
    "Packaged Foods": "Food Processing",
    "Packaging & Containers": "Packaging & Container",
    "Paper & Paper Products": "Paper/Forest Products",
    "Personal Services": "Business & Consumer Services",
    "Pharmaceutical Retailers": "Healthcare Support Services",
    "Pollution & Treatment Controls": "Environmental & Waste Services",
    "Publishing": "Publishing & Newspapers",
    "Railroads": "Transportation (Railroads)",
    "Real Estate - Development": "Real Estate (Development)",
    "Real Estate - Diversified": "Real Estate (General/Diversified)",
    "Real Estate Services": "Real Estate (Operations & Services)",
    "Recreational Vehicles": "Recreation",
    "Rental & Leasing Services": "Business & Consumer Services",
    "Residential Construction": "Homebuilding",
    "Resorts & Casinos": "Hotel/Gaming",
    "Restaurants": "Restaurant/Dining",
    "Scientific & Technical Instruments": "Electronics (General)",
    "Security & Protection Services": "Business & Consumer Services",
    "Semiconductor Equipment & Materials": "Semiconductor Equip",
    "Semiconductors": "Semiconductor",
    "Silver": "Precious Metals",
    "Software - Application": "Software (System & Application)",
    "Software - Infrastructure": "Software (System & Application)",
    "Solar": "Green & Renewable Energy",
    "Specialty Business Services": "Business & Consumer Services",
    "Specialty Chemicals": "Chemical (Specialty)",
    "Specialty Industrial Machinery": "Machinery",
    "Specialty Retail": "Retail (Special Lines)",
    "Staffing & Employment Services": "Business & Consumer Services",
    "Steel": "Steel",
    "Telecom Services": "Telecom. Services",
    "Textile Manufacturing": "Apparel",
    "Thermal Coal": "Coal & Related Energy",
    "Tobacco": "Tobacco",
    "Tools & Accessories": "Machinery",
    "Travel Services": "Hotel/Gaming",
    "Trucking": "Trucking",
    "Uranium": "Metals & Mining",
    "Utilities - Diversified": "Utility (General)",
    "Utilities - Independent Power Producers": "Power",
    "Utilities - Regulated Electric": "Utility (General)",
    "Utilities - Regulated Gas": "Utility (General)",
    "Utilities - Regulated Water": "Utility (Water)",
    "Utilities - Renewable": "Green & Renewable Energy",
    "Waste Management": "Environmental & Waste Services",
}
MARKET = "Total Market (without financials)"


def map_industry(industry: str | None) -> str:
    if not industry:
        return MARKET
    name = industry.replace(" — ", " - ").replace("—", " - ")
    if name.startswith("REIT"):
        return "Retail (REITs)" if "Retail" in name else "R.E.I.T."
    return INDUSTRY_MAP.get(name, MARKET)


def _text(node: Any) -> str:
    return " ".join(node.text_content().split())


def _rows(page: str) -> list[list[str]]:
    response = httpx.get(BASE + page, headers=BROWSER_HEADERS, timeout=25, follow_redirects=True)
    response.raise_for_status()
    document = html.fromstring(response.content)
    return [[_text(cell) for cell in row.xpath("./td|./th")] for row in document.xpath("//tr")]


def _table(page: str, first: str = "Industry Name") -> dict[str, dict[str, float | None]]:
    rows = _rows(page)
    start = next(i for i, row in enumerate(rows) if row and row[0].strip() == first)
    header = rows[start]
    table: dict[str, dict[str, float | None]] = {}
    for row in rows[start + 1 :]:
        if len(row) < 3 or not row[0]:
            continue
        values: dict[str, float | None] = {}
        for name, cell in zip(header[1:], row[1:]):
            values.setdefault(name, parse_number(cell))  # first column wins on duplicate names
        table[row[0]] = values
    return table


def _load_industries() -> dict[str, dict[str, float | None]]:
    pages = ["Betas.html", "wacc.html", "margin.html", "vebitda.html", "capex.html"]
    with ThreadPoolExecutor(5) as pool:
        betas, wacc, margin, multiples, capex = pool.map(_table, pages)
    result: dict[str, dict[str, float | None]] = {}
    for name, row in betas.items():
        result[name] = {
            "unlevered_beta": row.get("Unlevered beta corrected for cash") or row.get("Unlevered beta"),
            "debt_to_equity": row.get("D/E Ratio"),
            "wacc": wacc.get(name, {}).get("Cost of Capital"),
            "gross_margin": margin.get(name, {}).get("Gross Margin"),
            "operating_margin": margin.get(name, {}).get("Pre-tax Unadjusted Operating Margin"),
            "ev_ebitda": multiples.get(name, {}).get("EV/EBITDA"),
            "ev_ebit": multiples.get(name, {}).get("EV/EBIT"),
            "sales_to_capital": capex.get(name, {}).get("Sales/ Invested Capital (LTM)"),
        }
    if len(result) < 50:
        raise ValueError("Damodaran industry tables changed format")
    return result


def _load_country_premiums() -> dict[str, float]:
    premiums: dict[str, float] = {}
    for row in _rows("ctryprem.html"):
        if len(row) >= 6 and row[0] and row[4].endswith("%"):
            value = parse_number(row[4])
            if value and 0.02 < value < 0.4:
                premiums.setdefault(row[0], value)
    if "United States" not in premiums:
        raise ValueError("country premium table changed format")
    return premiums


def _load_ratings() -> list[dict[str, Any]]:
    ratings = []
    for row in _rows("ratings.htm"):
        if len(row) < 4 or not row[3].endswith("%"):
            continue
        low, high, spread = parse_number(row[0]), parse_number(row[1]), parse_number(row[3])
        if low is None or high is None or spread is None:
            continue
        ratings.append({"above": low, "rating": row[2], "spread": spread})
    if len(ratings) < 10:
        raise ValueError("ratings table changed format")
    return ratings


def _load_risk_free() -> dict[str, Any]:
    year = date.today().year
    for candidate in (year, year - 1):
        url = (
            "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            f"daily-treasury-rates.csv/{candidate}/all?type=daily_treasury_yield_curve&_format=csv"
        )
        response = httpx.get(url, headers=BROWSER_HEADERS, timeout=20, follow_redirects=True)
        lines = [line.replace('"', "").split(",") for line in response.text.strip().splitlines()]
        if len(lines) > 1 and "10 Yr" in lines[0]:
            value = parse_number(lines[1][lines[0].index("10 Yr")])
            if value:
                return {"rate": value / 100, "date": lines[1][0], "source": "US Treasury 10-year"}
    raise ValueError("Treasury yield data unavailable")


def _snapshot(name: str) -> Any:
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))[name]


def _live(name: str, ttl: float, load: Any) -> Any:
    try:
        return cached(f"ref:v1:{name}", ttl, load)
    except Exception as error:
        LOG.warning("Using the bundled %s table: %s", name, error)
        return _snapshot(name)


def industries() -> dict[str, dict[str, float | None]]:
    return _live("industries", 14 * DAY, _load_industries)


def country_premiums() -> dict[str, float]:
    return _live("country_premiums", 14 * DAY, _load_country_premiums)


def ratings() -> list[dict[str, Any]]:
    return _live("ratings", 14 * DAY, _load_ratings)


def risk_free() -> dict[str, Any]:
    return _live("risk_free", 12 * HOUR, _load_risk_free)


def industry_profile(industry: str | None) -> dict[str, Any]:
    table = industries()
    name = map_industry(industry)
    row = table.get(name) or table.get(MARKET) or {}
    return {"name": name if name in table else MARKET, **row}


if __name__ == "__main__":
    SNAPSHOT.write_text(
        json.dumps(
            {
                "taken": date.today().isoformat(),
                "industries": _load_industries(),
                "country_premiums": _load_country_premiums(),
                "ratings": _load_ratings(),
                "risk_free": _load_risk_free(),
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    print("Snapshot written to", SNAPSHOT)
