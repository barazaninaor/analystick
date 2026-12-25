"""Builds the full report for one symbol out of sources, fundamentals, valuation and scoring."""

from __future__ import annotations

import logging
import statistics
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any

from . import fundamentals as f
from . import reference, scoring, sources, valuation
from .cache import HOUR, cached
from .overview import overview
from .util import cagr, clean, div, known, med, num

LOG = logging.getLogger(__name__)
Row = dict[str, Any]
MINOR_UNITS = {"ILA": ("ILS", 100.0), "GBp": ("GBP", 100.0), "GBX": ("GBP", 100.0), "ZAc": ("ZAR", 100.0)}
BENCHMARK = "^GSPC"
LENDERS = {"Credit Services", "Capital Markets", "Mortgage Finance", "Financial Conglomerates"}
MULTIPLE_NAMES = {
    "pe": "P/E", "forward_pe": "Forward P/E", "ev_ebitda": "EV/EBITDA", "ev_sales": "EV/Sales", "pb": "P/B",
}


class Unsupported(ValueError):
    """The symbol exists but is not something this app can analyse."""


def is_financial(industry: str, ttm: Row) -> bool:
    """Firms whose raw material is money. Payment networks and exchanges are not included."""
    if industry.startswith("Banks") or (industry.startswith("Insurance") and "Brokers" not in industry):
        return True
    return industry in LENDERS and (div(ttm.get("total_assets"), ttm.get("revenue")) or 0) > 3.5


def moving_average(values: list[float], window: int) -> list[float | None]:
    out: list[float | None] = []
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= window:
            total -= values[i - window]
        out.append(round(total / window, 4) if i >= window - 1 else None)
    return out


def price_section(history: dict[str, Any], benchmark: dict[str, Any] | None, scale: float) -> dict[str, Any]:
    dates = history["dates"]
    close = [c / scale for c in history["close"]]
    adjusted = [c / scale for c in history["adjusted"]]
    index = dict(zip(benchmark["dates"], benchmark["adjusted"])) if benchmark else {}
    aligned: list[float | None] = []
    last = next((index[d] for d in dates if d in index), None)
    for day in dates:
        last = index.get(day, last)
        aligned.append(last)
    returns = []
    for label, days in (("1M", 30), ("6M", 182), ("1Y", 365), ("3Y", 1096), ("5Y", 1826), ("10Y", 3650)):
        start = bisect_left(dates, (date.fromisoformat(dates[-1]) - timedelta(days=days)).isoformat())
        if start == 0 and (date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days < days - 10:
            continue
        returns.append({
            "label": label,
            "stock": adjusted[-1] / adjusted[start] - 1 if adjusted[start] else None,
            "benchmark": aligned[-1] / aligned[start] - 1 if aligned[start] and aligned[-1] else None,
        })
    year = adjusted[-253:]
    moves = [b / a - 1 for a, b in zip(year, year[1:]) if a > 0]
    peak, drawdown = 0.0, 0.0
    for value in adjusted[-1260:]:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1 if peak else 0)
    return {
        "dates": dates, "close": [round(c, 4) for c in close],
        "sma50": moving_average(close, 50), "sma200": moving_average(close, 200),
        "total_return": [round(a, 4) for a in adjusted], "benchmark": aligned,
        "returns": returns, "volatility": statistics.stdev(moves) * 252**0.5 if len(moves) > 60 else None,
        "max_drawdown_5y": drawdown,
        "high_52w": max(close[-252:]), "low_52w": min(close[-252:]),
    }


def analyst_section(raw: dict[str, Any], ttm: Row, last_annual: Row, info: dict, currency: str, scale: float, price: float) -> dict[str, Any]:
    def period(name: str, key: str) -> dict[str, Any]:
        return next((r for r in raw.get(name, []) if r.get("period") == key), {})

    def fx(row: dict[str, Any]) -> float | None:
        source = row.get("currency")
        source, minor = MINOR_UNITS.get(source, (source, 1.0))
        try:
            return sources.fx_rate(source, currency) / minor if source else None
        except Exception:
            return None

    this, following = period("revenue_estimate", "0y"), period("revenue_estimate", "+1y")
    next_12m = next_year = None
    a, b = num(this.get("avg")), num(following.get("avg"))
    rate = fx(this)
    if a and b and rate and ttm.get("revenue") and ttm["revenue"] > 0:
        # Part of the current fiscal year is already inside the trailing twelve months.
        elapsed = (date.fromisoformat(ttm["period"]) - date.fromisoformat(last_annual["period"])).days / 365
        elapsed = min(max(elapsed, 0), 1)
        next_12m = ((1 - elapsed) * a + elapsed * b) * rate / ttm["revenue"] - 1
        next_year = b / a - 1
        reported = num(this.get("growth"))
        # Estimates on another accounting basis than the statements: use the analysts' own growth.
        if reported is not None and abs(next_12m - reported) > 0.25:
            next_12m = reported
    eps_rows = []
    for key, label in (("0q", "This quarter"), ("+1q", "Next quarter"), ("0y", "This year"), ("+1y", "Next year")):
        estimate, trend, revisions, sales = (
            period(n, key) for n in ("earnings_estimate", "eps_trend", "eps_revisions", "revenue_estimate")
        )
        if not estimate and not sales:
            continue
        unit, sales_unit = fx(estimate), fx(sales)
        now, before = num(trend.get("current")), num(trend.get("90daysAgo"))
        convert = lambda v, r: v * r if v is not None and r else None  # noqa: E731
        eps_rows.append({
            "label": label,
            "eps": convert(num(estimate.get("avg")), unit), "eps_low": convert(num(estimate.get("low")), unit),
            "eps_high": convert(num(estimate.get("high")), unit), "eps_growth": num(estimate.get("growth")),
            "analysts": num(estimate.get("numberOfAnalysts")),
            "revenue": convert(num(sales.get("avg")), sales_unit), "revenue_growth": num(sales.get("growth")),
            "revision_90d": (now - before) / abs(before) if now is not None and before else None,
            "up_30d": num(revisions.get("upLast30days")), "down_30d": num(revisions.get("downLast30days")),
        })
    surprises = [
        {"quarter": r.get("quarter"), "actual": num(r.get("epsActual")), "estimate": num(r.get("epsEstimate")),
         "surprise": num(r.get("surprisePercent"))}
        for r in raw.get("earnings_history", [])
    ]
    counts = period("recommendations", "0m")
    target = lambda key: num(info.get(key)) / scale if num(info.get(key)) else None  # noqa: E731
    mean_target = target("targetMeanPrice")
    return {
        "next_12m": next_12m, "next_year": next_year, "estimates": eps_rows, "surprises": surprises,
        "recommendations": {k: num(counts.get(k)) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")} if counts else None,
        "target": {"mean": mean_target, "low": target("targetLowPrice"), "high": target("targetHighPrice"),
                   "count": num(info.get("numberOfAnalystOpinions")), "upside": mean_target / price - 1 if mean_target else None},
    }


def ownership_section(raw: dict[str, Any], info: dict[str, Any]) -> dict[str, Any]:
    since = sources.recent_cutoff(183)
    bought = sold = 0.0
    buys = sells = 0
    recent = []
    for row in raw.get("transactions", []):
        text, when = str(row.get("Text") or ""), str(row.get("Start Date") or "")
        kind = "Buy" if text.startswith("Purchase") else "Sale" if text.startswith("Sale") else None
        if kind is None:
            continue  # grants, gifts and option exercises say little
        value = num(row.get("Value")) or 0.0
        if len(recent) < 10:
            recent.append({"name": row.get("Insider"), "role": row.get("Position"), "date": when, "kind": kind,
                           "shares": num(row.get("Shares")), "value": value})
        if when >= since:
            if kind == "Buy":
                bought, buys = bought + value, buys + 1
            else:
                sold, sells = sold + value, sells + 1
    return {
        "insider_percent": num(info.get("heldPercentInsiders")),
        "institution_percent": num(info.get("heldPercentInstitutions")),
        "short_float": num(info.get("shortPercentOfFloat")), "short_ratio": num(info.get("shortRatio")),
        "bought_6m": bought, "sold_6m": sold, "buys_6m": buys, "sells_6m": sells, "transactions": recent,
        "institutions": [
            {"name": r.get("Holder"), "percent": num(r.get("pctHeld")), "change": num(r.get("pctChange"))}
            for r in raw.get("institutions", [])
        ],
    }


def peer_row(info: dict[str, Any]) -> dict[str, Any]:
    # Yahoo divides a USD price by statements in another currency for foreign listings.
    mixed = info.get("currency") != info.get("financialCurrency")
    positive = lambda key: (num(info.get(key)) or 0) > 0 and num(info.get(key)) or None  # noqa: E731
    return {
        "symbol": info["symbol"], "name": info.get("shortName") or info.get("longName") or info["symbol"],
        "market_cap": num(info.get("marketCap")), "currency": MINOR_UNITS.get(info.get("currency"), (info.get("currency"),))[0],
        "pe": positive("trailingPE"), "forward_pe": positive("forwardPE"),
        "ev_ebitda": None if mixed else positive("enterpriseToEbitda"),
        "ev_sales": None if mixed else positive("enterpriseToRevenue"),
        "pb": None if mixed else positive("priceToBook"),
        "revenue_growth": num(info.get("revenueGrowth")), "operating_margin": num(info.get("operatingMargins")),
        "roe": num(info.get("returnOnEquity")),
    }


def pick_multiple(sector: str, financial: bool, ttm: Row, revenue_growth: float | None) -> tuple[str, str]:
    if financial:
        return "pb", "Banks and insurers are compared on book value, because debt is their raw material."
    if (ttm.get("ebitda") or 0) <= 0:
        return "ev_sales", "There is no operating profit yet, so sales is the only stable base."
    if sector in {"Energy", "Basic Materials", "Industrials", "Utilities", "Communication Services", "Real Estate"}:
        return "ev_ebitda", "Heavy assets and different debt levels make EV/EBITDA fairer than P/E."
    if (ttm.get("eps") or 0) <= 0:
        return "ev_ebitda", "Net earnings are negative, so a multiple of operating cash profit is used."
    return "forward_pe", "The company is profitable with moderate capital needs, so forward earnings are the usual base."


def multiples_section(peers: list[dict], ttm: Row, years: list[Row], price: float, shares: float, ev: float,
                      forward_eps: float | None, sector: str, financial: bool, growth: float | None) -> dict[str, Any]:
    cap = price * shares
    positive = lambda v: v if v is not None and v > 0 else None  # noqa: E731
    company = {
        "pe": positive(div(price, ttm.get("eps"))), "forward_pe": positive(div(price, forward_eps)),
        "ev_ebitda": None if financial else positive(div(ev, ttm.get("ebitda"))),
        "ev_sales": None if financial else positive(div(ev, ttm.get("revenue"))),
        "ps": positive(div(cap, ttm.get("revenue"))), "pb": positive(div(cap, ttm.get("equity"))),
        "p_ffo": positive(div(price, ttm.get("ffo_per_share"))),
        "p_fcf": None if financial else positive(div(cap, ttm.get("fcf"))),
        "ev_nopat": None if financial else positive(div(ev, ttm.get("nopat"))),
        "revenue_growth": growth, "operating_margin": ttm.get("operating_margin"), "roe": ttm.get("roe"),
    }
    medians = {k: med(p[k] for p in peers) if len(known(p[k] for p in peers)) >= 3 else None
               for k in (*MULTIPLE_NAMES, "revenue_growth", "operating_margin", "roe")}
    bridge = ev - cap
    base = {
        "pe": ttm.get("eps"), "forward_pe": forward_eps, "ev_ebitda": ttm.get("ebitda"),
        "ev_sales": ttm.get("revenue"), "pb": div(ttm.get("equity"), shares),
    }
    implied = []
    for key, name in MULTIPLE_NAMES.items():
        if company.get(key) is None or medians[key] is None or not base[key]:
            continue
        value = medians[key] * base[key]
        if key.startswith("ev"):
            value = (value - bridge) / shares
        if value > 0:
            implied.append({"key": key, "name": name, "peer_median": medians[key], "company": company[key],
                            "value": value, "upside": value / price - 1})
    primary, why = pick_multiple(sector, financial, ttm, growth)
    history = {k: med(y.get(k) for y in years[-5:]) for k in ("pe", "ps", "pb", "ev_ebitda", "p_ffo")}
    if financial:
        history["ev_ebitda"] = None
    return {
        "company": company, "peers": peers, "medians": medians, "implied": implied, "own_history": history,
        "primary": primary, "primary_name": MULTIPLE_NAMES[primary], "primary_why": why,
        "primary_vs_peers": div(company.get(primary), medians.get(primary)),
    }


def verdict(price: float, value: dict[str, Any] | None, multiples: dict, analysts: dict, ttm: Row, years: list[Row],
            dcf: dict | None, sector: str, trust: bool) -> dict[str, Any]:
    methods = []
    if value:
        methods.append({"name": "Cash-flow model" if dcf else "Return-on-equity model", "value": value["value"], "learn": "dcf" if dcf else "pb-ratio"})
    main = next((i for i in multiples["implied"] if i["key"] == multiples["primary"]), None)
    if main:
        methods.append({"name": f"Peers on {main['name']}", "value": main["value"], "learn": "multiples"})
    pe, eps = multiples["own_history"].get("pe"), ttm.get("eps")
    ffo = multiples["own_history"].get("p_ffo")
    if trust and ffo and (ttm.get("ffo_per_share") or 0) > 0:
        methods.append({"name": "Own 5-year P/FFO", "value": ffo * ttm["ffo_per_share"], "learn": "multiples"})
    elif pe and eps and eps > 0:
        methods.append({"name": "Own 5-year P/E", "value": pe * eps, "learn": "pe-ratio"})
    if analysts["target"]["mean"]:
        methods.append({"name": "Average analyst target", "value": analysts["target"]["mean"], "learn": "analyst-estimates"})
    for m in methods:
        m["upside"] = m["value"] / price - 1

    doubts = []
    if len(years) < 5:
        doubts.append("short financial history")
    if (date.today() - date.fromisoformat(ttm["period"])).days > 270:
        doubts.append("the latest statements found are old")
    if dcf and analysts["next_12m"] is None:
        doubts.append("no analyst sales estimates")
    if ttm.get("operating_margin") is not None and ttm["operating_margin"] <= 0.02 and dcf:
        doubts.append("little or no profit today")
    if dcf and (dcf["result"]["terminal_share"] or 0) > 0.8:
        doubts.append("most of the value lies beyond year 10")
    if sector == "Real Estate":
        doubts.append("property depreciation distorts operating profit")
    if sector in {"Energy", "Basic Materials"}:
        doubts.append("profits follow commodity prices")
    if value and value["bull_return"] - value["bear_return"] > 1.2:
        doubts.append("a wide gap between bear and bull case")
    if sum(1 for y in years[-5:] if (y.get("net_income") or 0) < 0) >= 2:
        doubts.append("loss-making years in the recent past")
    margins = med(y.get("operating_margin") for y in years[-10:])
    now = ttm.get("operating_margin")
    if dcf and margins and now and margins > 0 and now > 1.4 * margins and now - margins > 0.05:
        doubts.append("today's margin is far above its own history")
    values = [m["value"] for m in methods]
    if len(values) < 3:
        doubts.append("few cross-checks")
    if len(values) >= 3 and max(values) > 2 * max(min(values), 0.01):
        doubts.append("the methods disagree by more than two times")
    label = "Not rated"
    if value:
        upside = value["upside"]
        label = "Below model value" if upside > 0.2 else "Above model value" if upside < -0.2 else "Near model value"
    return {
        "label": label, "value": value["value"] if value else None, "upside": value["upside"] if value else None,
        "methods": methods, "agree_up": sum(1 for m in methods if m["upside"] > 0),
        "confidence": "Low" if len(doubts) >= 2 else "Medium" if doubts else "Higher", "doubts": doubts,
    }


FUND = "This is a fund, index or currency. Analystick analyses company shares only."
BLOCKED = "Yahoo Finance is limiting this server right now, and no other source covers this symbol. Try again later, or use the US symbol if there is one."


def share_factor(info_shares: float, statement_shares: float | None, country: str | None, symbol: str) -> float:
    """ADRs represent several ordinary shares (or a part of one)."""
    if not statement_shares or (country == "United States" and not symbol.startswith("BRK")):
        return 1.0
    ratio = info_shares / statement_shares
    if 0.67 < ratio < 1.5:
        return 1.0
    whole = ratio if ratio > 1 else 1 / ratio
    return ratio if abs(whole / round(whole) - 1) < 0.07 else 1.0


def backup_info(symbol: str, sec: dict[str, Any] | None, error: Exception) -> dict[str, Any]:
    """Company details without Yahoo's main feed. Refuses when the currency of the statements is unknown."""
    if "." not in symbol:
        try:
            info = sources.finviz_as_info(symbol)
        except Exception:
            raise error from None
        if sec:
            info["financialCurrency"] = sec["currency"] or "USD"
        elif info.get("country") != "United States":
            raise Unsupported(BLOCKED)
        return info

    try:
        listing = sources.yahoo_listing(symbol)
    except Exception:
        raise error from None
    if listing.get("instrumentType") not in (None, "EQUITY"):
        raise Unsupported(FUND)
    if not sec:
        raise Unsupported(BLOCKED)
    try:  # the same company is listed in the US, so its size and industry are known there
        home = sources.finviz_as_info(symbol.split(".")[0])
        currency = MINOR_UNITS.get(listing["currency"], (listing["currency"],))[0]
        market_cap = home["marketCap"] * sources.fx_rate("USD", currency)
    except Exception:
        raise Unsupported(BLOCKED) from None
    return {
        **{key: home.get(key) for key in ("sector", "industry", "country", "beta")},
        "shortName": listing.get("longName") or home["shortName"],
        "currency": listing["currency"], "financialCurrency": sec["currency"] or "USD",
        "currentPrice": listing["regularMarketPrice"], "marketCap": market_cap, "_fallback": True,
    }


def build(symbol: str) -> dict[str, Any]:
    notes: list[str] = []
    with ThreadPoolExecutor(10) as pool:
        jobs = {
            "info": pool.submit(sources.yahoo_info, symbol),
            "statements": pool.submit(sources.yahoo_statements, symbol),
            "history": pool.submit(sources.yahoo_history, symbol),
            "benchmark": pool.submit(sources.yahoo_history, BENCHMARK),
            "analysts": pool.submit(sources.yahoo_analysts, symbol),
            "ownership": pool.submit(sources.yahoo_ownership, symbol),
            "news": pool.submit(sources.yahoo_news, symbol),
            "sec": pool.submit(sources.sec_annual_for, symbol),
            "finviz": pool.submit(sources.finviz, symbol),
            "reference": pool.submit(lambda: (reference.industries(), reference.country_premiums(), reference.ratings(), reference.risk_free())),
        }

        def result(name: str, default: Any = None) -> Any:
            try:
                return jobs[name].result()
            except Exception as error:
                LOG.info("%s: %s unavailable: %s", symbol, name, error)
                return default

        try:
            info = jobs["info"].result()
        except Exception as error:
            info = backup_info(symbol, result("sec"), error)
            notes.append("Yahoo Finance answered only in part. Some numbers come from Finviz or SEC, and analyst estimates may be missing, which can change the model value a lot.")
        statements = result("statements", {"annual": {}, "quarterly": {}})
        sec, history, benchmark = result("sec"), result("history"), result("benchmark")
        raw_analysts, raw_ownership = result("analysts", {}), result("ownership", {})
        news, finviz = result("news", []), result("finviz")
        jobs["reference"].result()

    if info.get("quoteType") not in (None, "EQUITY"):
        raise Unsupported(FUND)
    trading, scale = MINOR_UNITS.get(info.get("currency"), (info.get("currency") or "USD", 1.0))
    price = num(info.get("currentPrice")) or num(info.get("regularMarketPrice")) or (history["close"][-1] if history else None)
    if not price:
        raise Unsupported("No current price is available for this symbol.")
    price /= scale
    market_cap = num(info.get("marketCap"))
    if not market_cap:
        count = num(info.get("sharesOutstanding"))
        if not count:
            raise Unsupported("The number of shares is not available for this symbol.")
        market_cap = count * price
    shares_now = market_cap / price

    # ------------------------------------------------------------ statements
    statement_currency = info.get("financialCurrency") or trading
    statement_currency = MINOR_UNITS.get(statement_currency, (statement_currency,))[0]
    sec_years = None
    if sec and sec["annual"]:
        if statements["annual"] and sec["currency"] != statement_currency:
            notes.append("SEC filings use another currency than Yahoo, so only Yahoo's years are shown.")
        else:
            sec_years = sec["annual"]
            if not statements["annual"]:
                statement_currency = sec["currency"] or statement_currency
                notes.append("Yahoo's statements were unavailable. The numbers come from SEC filings.")
    years = f.merge_years(statements["annual"], sec_years)
    if not years or not any(y.get("revenue") for y in years):
        raise Unsupported("No financial statements were found for this symbol.")
    years = [y for y in years if y.get("revenue") is not None]
    ttm = f.trailing_year(statements["quarterly"], years[-1])
    if ttm.get("revenue") is None:
        ttm = {**years[-1], "is_ttm": True}
    fx = sources.fx_rate(statement_currency, trading)
    if fx != 1:
        notes.append(f"Statements are in {statement_currency} and were converted to {trading} at today's rate for all years.")
    factor = share_factor(shares_now, ttm.get("shares"), info.get("country"), symbol)
    if factor != 1:
        notes.append("Per-share numbers were converted from ordinary shares to the traded share or ADR.")
    f.rescale([*years, ttm], fx, factor)
    for row in (*years, ttm):
        if row.get("shares") and row.get("net_income") is not None:
            own = row["net_income"] / row["shares"]
            if row.get("eps") is None or (factor != 1 and abs(row["eps"] - own) > 0.3 * abs(own)):
                row["eps"] = own
    if ttm.get("cash_flow_from_annual"):
        notes.append("Quarterly cash flow was incomplete, so cash flow is from the last full year.")

    newest = max(statements["quarterly"], default="")
    if newest > ttm["period"] and statements["quarterly"][newest].get("revenue") is not None:
        notes.append(f"The quarter ending {newest} is only partly available so far, so trailing numbers end on {ttm['period']}.")
    if "." in symbol and sec:
        notes.append(f"This company is also listed in the US as {symbol.split('.')[0]}. That symbol usually has more analyst data.")

    sector, industry = info.get("sector") or "", info.get("industry") or ""
    financial = is_financial(industry, ttm)
    f.enrich_all(years, ttm)
    if financial:
        blank = ("roic", "roic_ex_goodwill", "roic_rnd_adjusted", "capital_turnover", "net_debt_to_ebitda", "ccc", "dso",
                 "dsi", "dpo", "interest_coverage", "fcf", "fcf_margin", "cash_conversion", "fcf_per_share", "fcf_after_sbc",
                 "ebitda", "ebitda_margin", "operating_margin", "gross_margin", "invested_capital", "nopat", "nopat_margin", "current_ratio")
        for row in (*years, ttm):
            row.update(dict.fromkeys(blank))
    if history:
        f.attach_prices(years, history["dates"], [c / scale for c in history["close"]])

    net_other = (ttm.get("debt") or 0) + (ttm.get("minority") or 0) + (ttm.get("preferred") or 0) - (ttm.get("liquid_funds") or 0)
    enterprise = market_cap + net_other
    average = ttm.get("shares")
    diluted = max(shares_now, average) if average and average < 1.15 * shares_now else shares_now

    analysts = analyst_section(raw_analysts, ttm, years[-1], info, trading, scale, price)
    analysts["eps_next_5y"] = sources.parse_number(((finviz or {}).get("table") or {}).get("EPS next 5Y"))
    forward_eps = next((r["eps"] for r in analysts["estimates"] if r["label"] == "Next year" and r["eps"]), None)
    if forward_eps is None and fx == 1 and scale == 1:
        forward_eps = num(info.get("forwardEps"))

    capital = valuation.cost_of_capital(
        industry=industry, country=info.get("country"), market_cap=market_cap, debt=ttm.get("debt") or 0.0,
        coverage=ttm.get("interest_coverage"), tax=valuation_tax(info.get("country")), observed_beta=num(info.get("beta")),
        equity_only=financial,
    )
    profile = reference.industry_profile(industry)

    # ------------------------------------------------------------- valuation
    try:
        usd = sources.fx_rate(trading, "USD")
    except Exception:
        usd = 1.0
    property_trust = industry.startswith("REIT")
    dcf = bank = expected = None
    implied_growth = base_growth = None
    if financial:
        bank = valuation.financial_valuation(years, ttm, capital, price, shares_now)
        expected = bank["expected"] if bank else None
    elif property_trust:
        notes.append("Property trusts are not rated with the cash-flow model: book depreciation and constant property purchases break its logic. Use price to funds from operations (P/FFO) instead.")
    else:
        assumptions, dcf_notes = valuation.base_assumptions(
            years=years, ttm=ttm, capital=capital, shares=diluted, sector=sector, industry=industry, analyst=analysts, usd=usd,
        )
        try:
            cases = valuation.scenarios(assumptions)
            expected = valuation.expected_value(cases, price)
            reverse = valuation.reverse_dcf(assumptions, price)
            implied_growth, base_growth = reverse["implied_growth"], reverse["base_growth"]
            dcf = {
                "assumptions": assumptions, "notes": dcf_notes, "result": valuation.run_dcf(assumptions),
                "scenarios": cases, "expected": expected, "sensitivity": valuation.sensitivity(assumptions), "reverse": reverse,
            }
        except ValueError as error:
            notes.append(f"The cash-flow model could not run: {error}")

    span = min(5, len(years) - 1)
    eps_growth = cagr([y.get("eps") for y in years], span) if span >= 3 else None
    next_eps = next((r["eps_growth"] for r in analysts["estimates"] if r["label"] == "Next year"), None)
    peg_growth = next_eps if next_eps and next_eps > 0 else eps_growth

    peers = peer_section(symbol, info, finviz)
    last_growth = analysts["next_12m"] if analysts["next_12m"] is not None else years[-1].get("revenue_growth")
    multiples = multiples_section(peers, ttm, years, price, shares_now, enterprise, forward_eps, sector, financial, years[-1].get("revenue_growth"))
    anchors = valuation.anchors(years, ttm, price, shares_now, capital, peg_growth, financial)
    allocation = f.capital_allocation(years)
    incremental = f.incremental_returns(years) if not financial else {"roiic": None, "reinvestment_rate": None}
    dollar = scoring.one_dollar_test(years, market_cap)
    ownership = ownership_section(raw_ownership, info)
    prices = price_section(history, benchmark, scale) if history else None

    def last_known(series: list) -> float | None:
        return series[-1] if series else None

    sma200 = last_known(prices["sma200"]) if prices else None
    surprises = known(s["surprise"] for s in analysts["surprises"])
    expectations = {
        "revision_90d": next((r["revision_90d"] for r in analysts["estimates"] if r["label"] == "Next year"), None),
        "beats": float(sum(1 for s in surprises if s > 0)) if len(surprises) >= 4 else None,
        "short_float": ownership["short_float"], "vs_sma200": price / sma200 - 1 if sma200 else None,
    }
    score = scoring.scorecard({
        "years": years, "ttm": ttm, "capital": capital, "industry_profile": profile, "financial": financial, "price": price,
        "analyst": analysts, "incremental": incremental, "allocation": allocation, "one_dollar": dollar,
        "valuation": {"upside": expected["upside"] if expected else None, "implied_growth": implied_growth, "base_growth": base_growth},
        "multiples": multiples, "anchors": anchors, "expectations": expectations,
    })
    previous = num(info.get("previousClose")) or num(info.get("regularMarketPreviousClose"))
    cik = (sec or {}).get("cik")
    earnings_stamp = num(info.get("earningsTimestampStart")) or num(info.get("earningsTimestamp"))
    earnings_day = datetime.fromtimestamp(earnings_stamp, timezone.utc).date().isoformat() if earnings_stamp else None

    report = {
        "symbol": symbol, "name": info.get("longName") or info.get("shortName") or symbol,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "currency": trading,
        "financial": financial, "property_trust": property_trust, "notes": notes,
        "profile": {
            "sector": sector or None, "industry": industry or None, "country": info.get("country"),
            "website": info.get("website") if str(info.get("website") or "").startswith("http") else None,
            "employees": num(info.get("fullTimeEmployees")), "exchange": info.get("fullExchangeName") or info.get("exchange"),
            "summary": info.get("longBusinessSummary"),
            "officers": [{"name": o.get("name"), "title": o.get("title")} for o in (info.get("companyOfficers") or [])[:5]],
        },
        "quote": {
            "price": price, "change": price / (previous / scale) - 1 if previous else None, "market_cap": market_cap,
            "enterprise_value": None if financial else enterprise, "shares": shares_now,
            "dividend_yield": div(-(ttm.get("dividends") or 0), market_cap), "buyback_yield": div(-(ttm.get("buybacks") or 0), market_cap),
            "beta": num(info.get("beta")), "average_volume": num(info.get("averageVolume")),
            "next_earnings": earnings_day if earnings_day and earnings_day >= date.today().isoformat() else None,
        },
        "verdict": verdict(price, expected, multiples, analysts, ttm, years, dcf, sector, property_trust),
        "scorecard": score, "flags": scoring.red_flags(years, ttm, allocation, financial),
        "prices": prices, "years": years, "ttm": ttm, "quarters": quarters(statements["quarterly"], fx, factor),
        "growth": f.growth_table(years), "expected_growth": last_growth,
        "life_cycle": None if financial else f.life_cycle(ttm), "lynch": f.lynch_category(years, sector),
        "moat": None if financial else scoring.moat_evidence(years, ttm, capital["wacc"], profile),
        "incremental": incremental, "operating_leverage": None if financial else f.operating_leverage(years),
        "allocation": allocation, "one_dollar": dollar,
        "return_drivers": [d for d in (f.return_drivers(years, price, ttm, n) for n in (3, 5, 9)) if d],
        "cost_of_capital": capital, "dcf": dcf, "bank": bank, "anchors": anchors,
        "greenblatt": None if financial else valuation.greenblatt(ttm, enterprise),
        "multiples": multiples, "graham": scoring.graham_defensive(years, ttm, price, usd),
        "analysts": analysts, "ownership": ownership, "news": news,
        "links": links(symbol, cik),
    }
    return clean({**report, "overview": overview(report)})


def valuation_tax(country: str | None) -> float:
    return {"Israel": 0.23, "Ireland": 0.15, "Switzerland": 0.15, "Taiwan": 0.20, "United Kingdom": 0.25}.get(country or "", 0.25)


def peer_section(symbol: str, info: dict[str, Any], finviz: dict[str, Any] | None) -> list[dict[str, Any]]:
    names = (finviz or {}).get("peers") or []
    if not names and info.get("industryKey"):
        try:
            names = sources.industry_leaders(info["industryKey"])
        except Exception as error:
            LOG.info("%s: no industry peers: %s", symbol, error)
    names = [n for n in names if n != symbol and n != symbol.split(".")[0]][:8]
    return [peer_row(p) for p in sources.peer_infos(names)] if names else []


def quarters(raw: dict[str, dict], fx: float, factor: float) -> list[Row]:
    rows = []
    for end, values in sorted(raw.items()):
        revenue = values.get("revenue")
        if revenue is None:
            continue
        rows.append({
            "period": end, "revenue": revenue * fx,
            "gross_margin": div(values.get("gross_profit"), revenue), "operating_margin": div(values.get("operating_income"), revenue),
            "net_income": values["net_income"] * fx if values.get("net_income") is not None else None,
            "eps": values["eps"] * fx / factor if values.get("eps") is not None else None,
        })
    for i, row in enumerate(rows):
        before = next((r for r in rows[:i] if 350 <= (date.fromisoformat(row["period"]) - date.fromisoformat(r["period"])).days <= 380), None)
        row["yoy"] = row["revenue"] / before["revenue"] - 1 if before and before["revenue"] > 0 else None
    return rows


def links(symbol: str, cik: int | None) -> list[dict[str, str]]:
    out = [{"name": "Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{symbol}"}]
    if cik:
        base = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}&type="
        out += [
            {"name": "Annual reports (SEC)", "url": f"{base}10-K&count=20"},
            {"name": "Quarterly reports (SEC)", "url": f"{base}10-Q&count=20"},
            {"name": "Proxy statements (SEC)", "url": f"{base}DEF+14A&count=20"},
        ]
    if "." not in symbol:
        out.append({"name": "Finviz", "url": f"https://finviz.com/quote.ashx?t={symbol}"})
    return out


def analyze(symbol: str) -> dict[str, Any]:
    return cached(f"analysis:v3:{symbol}", HOUR / 2, lambda: build(symbol), stale_ok=False)


ADJUSTABLE = {
    "growth_1": (-0.5, 1.5), "growth_2": (-0.5, 1.0), "terminal_growth": (-0.05, 0.05), "margin_target": (-0.2, 0.9),
    "wacc": (0.03, 0.3), "growth_limit": (0.0, 1.0), "ronic": (0.03, 1.0), "sales_to_capital": (0.1, 20.0), "tax_target": (0.0, 0.5),
}


FIELD_NAMES = {
    "growth_1": "Sales growth in year 1", "growth_2": "Sales growth in year 2", "growth_limit": "The growth cap",
    "terminal_growth": "Long-run growth", "margin_target": "Operating margin", "wacc": "The discount rate",
    "ronic": "Return on new capital", "sales_to_capital": "Sales per unit of capital", "tax_target": "The tax rate",
}


def custom_dcf(symbol: str, changes: dict[str, float]) -> dict[str, Any]:
    report = analyze(symbol)
    if not report.get("dcf"):
        raise ValueError("There is no cash-flow model for this company.")
    base = dict(report["dcf"]["assumptions"])
    for key, value in changes.items():
        low, high = ADJUSTABLE[key]
        if not low <= value <= high:
            span = f"{low:g} and {high:g}" if key == "sales_to_capital" else f"{low:.0%} and {high:.0%}"
            raise ValueError(f"{FIELD_NAMES[key]} must be between {span}.")
        if key == "wacc":  # the long-run rate moves by the same amount
            base["wacc_mature"] += value - base["wacc"]
        base[key] = value
    price = report["quote"]["price"]
    result = valuation.run_dcf(base)
    return clean({"assumptions": base, "result": result, "upside": result["value_per_share"] / price - 1})
