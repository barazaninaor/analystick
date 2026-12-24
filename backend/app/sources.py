"""Fetching raw data: Yahoo Finance, SEC EDGAR and Finviz.

Each function returns plain Python data and raises on failure. The caller decides
what is essential and what is only nice to have.
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Callable
from urllib.parse import parse_qs, quote, urlparse

import httpx
import pandas as pd
import yfinance as yf
from lxml import html

from .cache import DAY, HOUR, cached
from .util import BROWSER_HEADERS, num, parse_number

LOG = logging.getLogger(__name__)
SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,14}$")
# SEC asks automated clients to identify themselves; this is a generic client name.
SEC_HEADERS = {"User-Agent": "Analystick personal research tool admin@example.com"}


class NotFound(LookupError):
    """The symbol does not exist at the data provider."""


# ---------------------------------------------------------------- Yahoo Finance

# canonical field -> Yahoo row names, in order of preference
INCOME = {
    "revenue": ("Total Revenue", "Operating Revenue"),
    "cogs": ("Cost Of Revenue", "Reconciled Cost Of Revenue"),
    "gross_profit": ("Gross Profit",),
    "rnd": ("Research And Development",),
    "sga": ("Selling General And Administration",),
    "operating_income": ("Operating Income", "Total Operating Income As Reported", "EBIT"),
    "reported_operating_income": ("Total Operating Income As Reported",),
    "interest_expense": ("Interest Expense", "Interest Expense Non Operating"),
    "pretax_income": ("Pretax Income",),
    "tax": ("Tax Provision",),
    "net_income": ("Net Income Common Stockholders", "Net Income"),
    "eps": ("Diluted EPS", "Basic EPS"),
    "shares": ("Diluted Average Shares", "Basic Average Shares"),
}
BALANCE = {
    "cash": ("Cash And Cash Equivalents", "Cash Cash Equivalents And Federal Funds Sold"),
    "cash_and_sti": ("Cash Cash Equivalents And Short Term Investments",),
    "receivables": ("Accounts Receivable", "Receivables"),
    "inventory": ("Inventory",),
    "current_assets": ("Current Assets",),
    "ppe": ("Net PPE",),
    "goodwill": ("Goodwill",),
    "intangibles": ("Other Intangible Assets",),
    "total_assets": ("Total Assets",),
    "payables": ("Accounts Payable", "Payables"),
    "current_liabilities": ("Current Liabilities",),
    "debt": ("Total Debt",),
    "long_term_debt": ("Long Term Debt", "Long Term Debt And Capital Lease Obligation"),
    "current_debt": ("Current Debt And Capital Lease Obligation", "Current Debt"),
    "total_liabilities": ("Total Liabilities Net Minority Interest",),
    "equity": ("Common Stock Equity", "Stockholders Equity"),
    "minority": ("Minority Interest",),
    "preferred": ("Preferred Stock Equity", "Preferred Stock"),
    "lt_investments": ("Investments And Advances", "Long Term Equity Investment"),
}
CASHFLOW = {
    "cfo": ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"),
    "capex": ("Capital Expenditure",),
    "da": ("Depreciation And Amortization", "Depreciation Amortization Depletion"),
    "sbc": ("Stock Based Compensation",),
    "dividends": ("Cash Dividends Paid", "Common Stock Dividend Paid"),
    "buybacks": ("Repurchase Of Capital Stock", "Common Stock Payments"),
    "issuance": ("Issuance Of Capital Stock", "Common Stock Issuance"),
    "acquisitions": ("Purchase Of Business", "Net Business Purchase And Sale"),
    "cfi": ("Investing Cash Flow", "Cash Flow From Continuing Investing Activities"),
    "cff": ("Financing Cash Flow", "Cash Flow From Continuing Financing Activities"),
}


def _frame_rows(frame: Any, fields: dict[str, tuple[str, ...]]) -> dict[str, dict[str, float]]:
    """DataFrame (rows = items, columns = period ends) -> {period_end: {field: value}}."""
    result: dict[str, dict[str, float]] = {}
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return result
    for column in frame.columns:
        values: dict[str, float] = {}
        for field, names in fields.items():
            for name in names:
                if name in frame.index:
                    cell = frame.at[name, column]
                    value = num(cell.iloc[0] if isinstance(cell, pd.Series) else cell)
                    if value is not None:
                        values[field] = value
                        break
        if values:
            result[pd.Timestamp(column).date().isoformat()] = values
    return result


def _merge(*parts: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    merged: dict[str, dict[str, float]] = {}
    for part in parts:
        for period, values in part.items():
            merged.setdefault(period, {}).update(values)
    return dict(sorted(merged.items()))


def _records(frame: Any, limit: int = 50) -> list[dict[str, Any]]:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return []
    table = frame.head(limit).reset_index()
    out = []
    for row in table.to_dict("records"):
        out.append(
            {
                str(k): (
                    v.isoformat()[:10]
                    if isinstance(v, (datetime, date, pd.Timestamp)) and not pd.isna(v)
                    else None
                    if (isinstance(v, float) and v != v) or v is pd.NaT
                    else v.item()
                    if hasattr(v, "item")
                    else v
                )
                for k, v in row.items()
            }
        )
    return out


def yahoo_info(symbol: str) -> dict[str, Any]:
    def load() -> dict[str, Any]:
        info = yf.Ticker(symbol).get_info() or {}
        if not (info.get("shortName") or info.get("longName")):
            raise NotFound(symbol)
        return info

    return cached(f"yahoo:info:v1:{symbol}", HOUR, load)


def yahoo_statements(symbol: str) -> dict[str, Any]:
    def load() -> dict[str, Any]:
        ticker = yf.Ticker(symbol)
        names = [
            "income_stmt", "balance_sheet", "cashflow",
            "quarterly_income_stmt", "quarterly_balance_sheet", "quarterly_cashflow",
        ]
        frames = {name: _attempt(lambda n=name: getattr(ticker, n)) for name in names}
        annual = _merge(
            _frame_rows(frames["income_stmt"], INCOME),
            _frame_rows(frames["balance_sheet"], BALANCE),
            _frame_rows(frames["cashflow"], CASHFLOW),
        )
        quarterly = _merge(
            _frame_rows(frames["quarterly_income_stmt"], INCOME),
            _frame_rows(frames["quarterly_balance_sheet"], BALANCE),
            _frame_rows(frames["quarterly_cashflow"], CASHFLOW),
        )
        if not annual and not quarterly:
            raise ValueError(f"Yahoo returned no statements for {symbol}")
        return {"annual": annual, "quarterly": quarterly}

    return cached(f"yahoo:statements:v2:{symbol}", 12 * HOUR, load)


def yahoo_history(symbol: str) -> dict[str, Any]:
    """Ten years of daily closes. `adjusted` includes dividends, `close` only splits."""

    def load() -> dict[str, Any]:
        frame = yf.Ticker(symbol).history(period="10y", interval="1d", auto_adjust=False)
        frame = frame[frame["Close"].notna()]
        if frame.empty:
            raise ValueError(f"No price history for {symbol}")
        splits = frame["Stock Splits"] if "Stock Splits" in frame else pd.Series(dtype=float)
        return {
            "dates": [d.date().isoformat() for d in frame.index],
            "close": [round(float(v), 4) for v in frame["Close"]],
            "adjusted": [round(float(v), 4) for v in frame["Adj Close"]],
            "volume": [int(v) if v == v else 0 for v in frame["Volume"]],
            "splits": [
                {"date": d.date().isoformat(), "ratio": float(r)} for d, r in splits.items() if r
            ],
        }

    return cached(f"yahoo:history:v1:{symbol}", HOUR, load)


def yahoo_listing(symbol: str) -> dict[str, Any]:
    """Name, currency and price from the chart feed, which usually answers when Yahoo blocks the rest."""

    def load() -> dict[str, Any]:
        ticker = yf.Ticker(symbol)
        ticker.history(period="5d")
        meta = ticker.history_metadata or {}
        if not meta.get("currency") or not meta.get("regularMarketPrice"):
            raise NotFound(symbol)
        return {key: meta.get(key) for key in ("currency", "longName", "shortName", "instrumentType", "regularMarketPrice")}

    return cached(f"yahoo:listing:v1:{symbol}", HOUR, load)


def yahoo_splits(symbol: str) -> list[dict[str, Any]]:
    """Every split on record, needed to adjust old SEC per-share numbers."""

    def load() -> list[dict[str, Any]]:
        series = yf.Ticker(symbol).splits
        return [{"date": d.date().isoformat(), "ratio": float(r)} for d, r in series.items() if r]

    return cached(f"yahoo:splits:v1:{symbol}", DAY, load)


def yahoo_analysts(symbol: str) -> dict[str, Any]:
    names = {
        "earnings_estimate": "earnings_estimate",
        "revenue_estimate": "revenue_estimate",
        "eps_trend": "eps_trend",
        "eps_revisions": "eps_revisions",
        "growth_estimates": "growth_estimates",
        "earnings_history": "earnings_history",
        "recommendations": "recommendations_summary",
    }

    def load() -> dict[str, Any]:
        ticker = yf.Ticker(symbol)
        return {key: _records(_attempt(lambda a=attr: getattr(ticker, a))) for key, attr in names.items()}

    return cached(f"yahoo:analysts:v1:{symbol}", 12 * HOUR, load)


def yahoo_ownership(symbol: str) -> dict[str, Any]:
    def load() -> dict[str, Any]:
        ticker = yf.Ticker(symbol)
        return {
            "transactions": _records(_attempt(lambda: ticker.insider_transactions), 200),
            "institutions": _records(_attempt(lambda: ticker.institutional_holders), 10),
        }

    return cached(f"yahoo:ownership:v1:{symbol}", 12 * HOUR, load)


def yahoo_news(symbol: str) -> list[dict[str, Any]]:
    def load() -> list[dict[str, Any]]:
        items = yf.Search(symbol, max_results=1, news_count=8).news or []
        out = []
        for item in items:
            link = str(item.get("link") or "")
            if not link.startswith("https://") or not item.get("title"):
                continue
            stamp = num(item.get("providerPublishTime"))
            out.append(
                {
                    "title": item["title"],
                    "publisher": item.get("publisher"),
                    "link": link,
                    "date": date.fromtimestamp(stamp).isoformat() if stamp else None,
                }
            )
        return out

    return cached(f"yahoo:news:v1:{symbol}", HOUR, load)


def yahoo_search(query: str) -> list[dict[str, Any]]:
    def load() -> list[dict[str, Any]]:
        quotes = yf.Search(query, max_results=10, news_count=0).quotes or []
        return [
            {
                "symbol": q["symbol"],
                "name": q.get("longname") or q.get("shortname") or q["symbol"],
                "exchange": q.get("exchDisp") or q.get("exchange"),
            }
            for q in quotes
            if q.get("quoteType") == "EQUITY" and q.get("symbol")
        ]

    return cached(f"yahoo:search:v1:{query.lower()}", DAY, load)


def industry_leaders(industry_key: str) -> list[str]:
    """Largest companies of an industry, used when Finviz has no peer list."""

    def load() -> list[str]:
        table = yf.Industry(industry_key).top_companies
        return [str(s) for s in table.index][:10] if isinstance(table, pd.DataFrame) else []

    return cached(f"yahoo:industry:v1:{industry_key}", 7 * DAY, load)


def fx_rate(source: str, target: str) -> float:
    """Units of `target` for one unit of `source`."""
    if source == target:
        return 1.0

    def load() -> float:
        try:
            frame = yf.Ticker(f"{source}{target}=X").history(period="5d")
            return float(frame["Close"].dropna().iloc[-1])
        except Exception:  # daily reference rates, good enough when Yahoo is blocked
            response = httpx.get("https://open.er-api.com/v6/latest/USD", timeout=12)
            response.raise_for_status()
            rates = response.json()["rates"]
            return rates[target] / rates[source]

    return cached(f"yahoo:fx:v1:{source}{target}", 12 * HOUR, load)


def _attempt(call: Callable[[], Any]) -> Any:
    try:
        return call()
    except Exception as error:
        LOG.info("Optional Yahoo field unavailable: %s", error)
        return None


# ------------------------------------------------------------------- SEC EDGAR

# canonical field -> tags. Entries are tried in order, filling years still missing.
SEC_FLOW = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
        "RevenuesNetOfInterestExpense", "Revenue",
    ),
    "cogs": ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfSales"),
    "gross_profit": ("GrossProfit",),
    "rnd": ("ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"),
    "sga": ("SellingGeneralAndAdministrativeExpense",),
    "operating_income": ("OperatingIncomeLoss", "ProfitLossFromOperatingActivities"),
    "interest_expense": ("InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "FinanceCosts"),
    "pretax_income": (
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        "ProfitLossBeforeTax",
    ),
    "tax": ("IncomeTaxExpenseBenefit", "IncomeTaxExpenseContinuingOperations"),
    "net_income": (
        "NetIncomeLossAvailableToCommonStockholdersBasic", "NetIncomeLoss",
        "ProfitLossAttributableToOwnersOfParent", "ProfitLoss",
    ),
    "eps": ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic",
            "DilutedEarningsLossPerShare"),
    "shares": ("WeightedAverageNumberOfDilutedSharesOutstanding",
               "WeightedAverageNumberOfSharesOutstandingBasic", "AdjustedWeightedAverageShares"),
    "cfo": ("NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
            "CashFlowsFromUsedInOperatingActivities"),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
              "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"),
    "da": ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
           "DepreciationAndAmortization", "Depreciation", "DepreciationAndAmortisationExpense"),
    "sbc": ("ShareBasedCompensation", "AdjustmentsForSharebasedPayments"),
    "dividends": ("PaymentsOfDividendsCommonStock", "PaymentsOfDividends",
                  "DividendsPaidClassifiedAsFinancingActivities"),
    "buybacks": ("PaymentsForRepurchaseOfCommonStock", "PaymentsToAcquireOrRedeemEntitysShares"),
    "issuance": ("ProceedsFromIssuanceOfCommonStock", "ProceedsFromStockOptionsExercised",
                 "ProceedsFromIssuingShares"),
    "acquisitions": ("PaymentsToAcquireBusinessesNetOfCashAcquired",),
    "cfi": ("NetCashProvidedByUsedInInvestingActivities", "CashFlowsFromUsedInInvestingActivities"),
    "cff": ("NetCashProvidedByUsedInFinancingActivities", "CashFlowsFromUsedInFinancingActivities"),
}
SEC_STOCK = {
    "cash": ("CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "CashAndCashEquivalents"),
    "short_investments": ("ShortTermInvestments", "MarketableSecuritiesCurrent",
                          "AvailableForSaleSecuritiesDebtSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent"),
    "receivables": ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent", "TradeAndOtherCurrentReceivables"),
    "inventory": ("InventoryNet", "Inventories"),
    "current_assets": ("AssetsCurrent", "CurrentAssets"),
    "ppe": ("PropertyPlantAndEquipmentNet", "PropertyPlantAndEquipment"),
    "goodwill": ("Goodwill",),
    "intangibles": ("FiniteLivedIntangibleAssetsNet", "IntangibleAssetsNetExcludingGoodwill"),
    "total_assets": ("Assets",),
    "payables": ("AccountsPayableCurrent", "AccountsPayableTradeCurrent", "TradeAndOtherCurrentPayables"),
    "current_liabilities": ("LiabilitiesCurrent", "CurrentLiabilities"),
    "long_term_debt": ("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebt"),
    "debt_current_portion": ("LongTermDebtCurrent", "DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"),
    "short_borrowings": ("CommercialPaper", "ShortTermBorrowings"),
    "lease_noncurrent": ("OperatingLeaseLiabilityNoncurrent",),
    "lease_current": ("OperatingLeaseLiabilityCurrent",),
    "total_liabilities": ("Liabilities",),
    "equity": ("StockholdersEquity", "EquityAttributableToOwnersOfParent",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
    "minority": ("MinorityInterest", "NoncontrollingInterests"),
    "lt_investments": ("LongTermInvestments", "MarketableSecuritiesNoncurrent",
                       "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent", "AvailableForSaleSecuritiesNoncurrent"),
}
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A", "10-KT"}
OUTFLOWS = ("capex", "dividends", "buybacks", "acquisitions")  # SEC reports payments as positive


def _sec_get(url: str) -> Any:
    response = httpx.get(url, headers=SEC_HEADERS, timeout=30)
    response.raise_for_status()
    return response.json()


def sec_cik(symbol: str) -> dict[str, Any] | None:
    def load() -> dict[str, Any]:
        rows = _sec_get("https://www.sec.gov/files/company_tickers.json").values()
        return {row["ticker"].upper(): {"cik": row["cik_str"], "name": row["title"]} for row in rows}

    return cached("sec:tickers:v1", 7 * DAY, load).get(symbol.replace(".", "-"))


def parse_company_facts(facts: dict[str, Any], splits: list[dict[str, Any]]) -> dict[str, Any]:
    """Reduce SEC company facts to {period_end: {field: value}} for fiscal years."""
    taxonomies = facts.get("facts", {})
    tags = {**taxonomies.get("ifrs-full", {}), **taxonomies.get("us-gaap", {})}
    annual: dict[str, dict[str, float]] = {}
    currencies: dict[str, int] = {}

    def entries(tag: str) -> tuple[str, list[dict[str, Any]]]:
        units = tags.get(tag, {}).get("units", {})
        if not units:
            return "", []
        unit = max(units, key=lambda u: len(units[u]))
        return unit, units[unit]

    def latest(tag: str, flow: bool) -> dict[str, dict[str, Any]]:
        unit, rows = entries(tag)
        best: dict[str, dict[str, Any]] = {}
        for row in rows:
            if row.get("form") not in ANNUAL_FORMS or row.get("val") is None:
                continue
            if flow:
                if "start" not in row:
                    continue
                days = (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days
                if not 340 <= days <= 385:
                    continue
            current = best.get(row["end"])
            if current is None or row.get("filed", "") >= current.get("filed", ""):
                best[row["end"]] = row
        if best and "/" not in unit and unit != "shares":
            currencies[unit] = currencies.get(unit, 0) + 1
        return best

    for field, names in SEC_FLOW.items():
        for tag in names:
            for end, row in latest(tag, True).items():
                values = annual.setdefault(end, {})
                if field in values:
                    continue
                value = float(row["val"])
                if field in ("eps", "shares"):
                    factor = 1.0
                    for split in splits:
                        if split["date"] > row.get("filed", ""):
                            factor *= split["ratio"]
                    value = value / factor if field == "eps" else value * factor
                values[field] = -abs(value) if field in OUTFLOWS else value
    for field, names in SEC_STOCK.items():
        for tag in names:
            for end, row in latest(tag, False).items():
                # balance-sheet dates that are not a fiscal year end are ignored
                if end in annual and field not in annual[end]:
                    annual[end][field] = float(row["val"])

    for values in annual.values():
        if "cash" in values:
            values["cash_and_sti"] = values["cash"] + values.get("short_investments", 0.0)
        parts = [
            values.get(k)
            for k in ("long_term_debt", "debt_current_portion", "short_borrowings", "lease_noncurrent", "lease_current")
        ]
        if any(p is not None for p in parts):
            values["debt"] = sum(p or 0.0 for p in parts)
        for helper in ("short_investments", "debt_current_portion", "short_borrowings", "lease_noncurrent", "lease_current"):
            values.pop(helper, None)

    full = {end: v for end, v in annual.items() if "net_income" in v or "revenue" in v}
    currency = max(currencies, key=lambda c: currencies[c]) if currencies else None
    return {"annual": dict(sorted(full.items())), "currency": currency}


def sec_annual(symbol: str) -> dict[str, Any] | None:
    """Ten-plus years of annual numbers for companies that file with the SEC."""
    company = sec_cik(symbol)
    if company is None:
        return None

    def load() -> dict[str, Any]:
        facts = _sec_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{company['cik']:010d}.json")
        splits = _attempt(lambda: yahoo_splits(symbol)) or []
        return {**parse_company_facts(facts, splits), "cik": company["cik"]}

    return cached(f"sec:annual:v2:{symbol}", DAY, load)


def sec_annual_for(symbol: str) -> dict[str, Any] | None:
    """Also covers shares listed abroad when the same company files with the SEC (TEVA.TA -> TEVA)."""
    base, _, suffix = symbol.partition(".")
    if not suffix:
        return sec_annual(symbol)
    company = sec_cik(base)
    name = str(yahoo_listing(symbol).get("longName") or "").lower().split()
    if company and name and company["name"].lower().split()[0].strip(".,") == name[0].strip(".,"):
        return sec_annual(base)
    return None


# --------------------------------------------------------------------- Finviz


def finviz(symbol: str) -> dict[str, Any]:
    """Snapshot table and peer list. Covers US-listed stocks only."""

    def load() -> dict[str, Any]:
        url = f"https://finviz.com/quote.ashx?t={quote(symbol)}"
        response = httpx.get(url, headers=BROWSER_HEADERS, timeout=12, follow_redirects=True)
        response.raise_for_status()
        document = html.fromstring(response.content)
        cells = [
            " ".join(c.text_content().split())
            for c in document.xpath('//table[contains(@class,"snapshot-table2")]//td')
        ]
        table: dict[str, str] = {}
        for label, value in zip(cells[::2], cells[1::2]):
            # "EPS next Y" appears twice: first the estimate in dollars, then its growth
            table[label if label not in table else f"{label} %"] = value
        if "Price" not in table:
            raise ValueError(f"Finviz has no snapshot for {symbol}")
        peers: list[str] = []
        for link in document.xpath("//a"):
            if " ".join(link.text_content().split()) == "Peers":
                query = parse_qs(urlparse(link.get("href") or "").query)
                peers = [p for p in query.get("t", [""])[0].split(",") if SYMBOL.fullmatch(p) and p != symbol]
                break
        about: dict[str, str] = {}
        for link in document.xpath("//a[contains(@href, 'f=')]"):
            chosen = parse_qs(urlparse(link.get("href")).query).get("f", [""])[0]
            for prefix, name in (("sec_", "sector"), ("industry_", "industry"), ("geo_", "country")):
                if chosen.startswith(prefix):
                    about.setdefault(name, " ".join(link.text_content().split()))
        return {"table": table, "peers": peers[:10], "about": about}

    return cached(f"finviz:v3:{symbol}", 6 * HOUR, load)


def finviz_as_info(symbol: str) -> dict[str, Any]:
    """The subset of Yahoo's `info` that Finviz can stand in for when Yahoo is blocked."""
    page = finviz(symbol)
    table, about = page["table"], page["about"]
    get: Callable[[str], float | None] = lambda name: parse_number((table.get(name) or "").split(" ")[0])
    price, previous = get("Price"), get("Prev Close")
    company = sec_cik(symbol)
    pct = lambda name: get(name)  # noqa: E731  (percent cells are already fractions)
    return {
        "shortName": company["name"].title() if company else symbol,
        "sector": {"Financial": "Financial Services"}.get(about.get("sector", ""), about.get("sector")),
        "industry": about.get("industry"),
        "country": {"USA": "United States"}.get(about.get("country", ""), about.get("country")),
        "currency": "USD",
        "financialCurrency": "USD",
        "currentPrice": price,
        "previousClose": previous,
        "marketCap": get("Market Cap"),
        "sharesOutstanding": get("Shs Outstand"),
        "floatShares": get("Shs Float"),
        "trailingPE": get("P/E"),
        "forwardPE": get("Forward P/E"),
        "priceToBook": get("P/B"),
        "trailingEps": get("EPS (ttm)"),
        "forwardEps": get("EPS next Y"),
        "beta": get("Beta"),
        "enterpriseToEbitda": get("EV/EBITDA"),
        "enterpriseToRevenue": get("EV/Sales"),
        "returnOnEquity": pct("ROE"),
        "operatingMargins": pct("Oper. Margin"),
        "grossMargins": pct("Gross Margin"),
        "shortPercentOfFloat": pct("Short Float"),
        "shortRatio": get("Short Ratio"),
        "heldPercentInsiders": pct("Insider Own"),
        "heldPercentInstitutions": pct("Inst Own"),
        "targetMeanPrice": get("Target Price"),
        "recommendationMean": get("Recom"),
        "fiftyTwoWeekHigh": get("52W High"),
        "fiftyTwoWeekLow": get("52W Low"),
        "averageVolume": get("Avg Volume"),
        "_fallback": True,
    }


def peer_infos(symbols: list[str]) -> list[dict[str, Any]]:
    def one(symbol: str) -> dict[str, Any] | None:
        try:
            return {"symbol": symbol, **yahoo_info(symbol)}
        except Exception:
            try:
                return {"symbol": symbol, **finviz_as_info(symbol)}
            except Exception as error:
                LOG.info("Peer %s unavailable: %s", symbol, error)
                return None

    with ThreadPoolExecutor(5) as pool:
        return [info for info in pool.map(one, symbols) if info]


def recent_cutoff(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()
