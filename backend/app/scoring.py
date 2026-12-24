"""Transparent checklists. Every score is simply the share of checks passed.

A check has `ok` True / False, or None when the data is missing (it is then left
out of the score). `learn` is the id of a topic on the Knowledge page.
"""

from __future__ import annotations

from typing import Any

from .util import cagr, div, known, med

Row = dict[str, Any]


def check(label: str, value: float | None, kind: str, target: str, ok: bool | None, learn: str) -> dict[str, Any]:
    return {
        "label": label, "value": value, "kind": kind, "target": target,
        "ok": None if value is None else bool(ok) if ok is not None else None, "learn": learn,
    }


def at_least(label: str, value: float | None, limit: float, kind: str, target: str, learn: str) -> dict[str, Any]:
    return check(label, value, kind, target, value is not None and value >= limit, learn)


def at_most(label: str, value: float | None, limit: float, kind: str, target: str, learn: str) -> dict[str, Any]:
    return check(label, value, kind, target, value is not None and value <= limit, learn)


def pillar(key: str, name: str, learn: str, checks: list[dict[str, Any]]) -> dict[str, Any]:
    rated = [c for c in checks if c["ok"] is not None]
    passed = sum(1 for c in rated if c["ok"])
    return {
        "key": key, "name": name, "learn": learn, "checks": checks, "passed": passed,
        "rated": len(rated), "score": round(100 * passed / len(rated)) if len(rated) >= 2 else None,
    }


def _change(rows: list[Row], field: str, back: int = 1) -> float | None:
    if len(rows) <= back or rows[-1].get(field) is None or not rows[-1 - back].get(field):
        return None
    return rows[-1][field] / rows[-1 - back][field] - 1


def one_dollar_test(years: list[Row], market_cap: float) -> dict[str, Any] | None:
    """Buffett: did each retained dollar create at least a dollar of market value?"""
    span = min(5, len(years) - 1)
    if span < 3:
        return None
    start = years[-1 - span]
    window = years[-span:]
    if not start.get("price") or not start.get("shares") or any(y.get("net_income") is None for y in window):
        return None
    retained = sum(y["net_income"] + (y.get("dividends") or 0) + (y.get("buybacks") or 0) for y in window)
    earned = sum(y["net_income"] for y in window)
    created = market_cap - start["price"] * start["shares"]
    return {
        "from": start["period"], "retained": retained, "value_created": created,
        "ratio": created / retained if earned > 0 and retained > 0.1 * earned else None,
    }


def scorecard(c: dict[str, Any]) -> dict[str, Any]:
    """`c` is the context assembled in analysis.py."""
    years: list[Row] = c["years"]
    ttm: Row = c["ttm"]
    recent = years[-5:]
    span = min(5, len(years) - 1)
    wacc = c["capital"]["wacc"]
    industry = c["industry_profile"]
    financial = c["financial"]
    price = c["price"]

    if financial:
        coe = c["capital"]["cost_of_equity"]
        roe = med(y.get("roe") for y in recent)
        low = min(known(y.get("roe") for y in recent), default=None)
        quality = [
            check("Return on equity, 5-year median", roe, "pct", f"above cost of equity ({coe:.1%})", roe is not None and roe > coe, "roe"),
            at_least("Worst return on equity in 5 years", low, 0.05, "pct", "at least 5%", "roe"),
            at_least("Return on assets", div(ttm.get("net_income"), ttm.get("total_assets")), 0.01, "pct2", "at least 1%", "roe"),
        ]
        health = [
            at_least("Equity to assets", div(ttm.get("equity"), ttm.get("total_assets")), 0.08, "pct", "at least 8%", "financial-health"),
            check("Profitable years in the last 5", float(sum(1 for y in recent if (y.get("net_income") or 0) > 0)), "num0",
                  "every year", all((y.get("net_income") or 0) > 0 for y in recent), "financial-health"),
        ]
    else:
        roic = med(y.get("roic") for y in recent)
        trend = None
        rs = [min(v, 1.0) for v in known(y.get("roic") for y in years[-6:])]
        if len(rs) >= 4:
            trend = med(rs[-2:]) - med(rs[:2])
        margins = known(y.get("gross_margin") for y in recent)
        swing = max(margins) - min(margins) if len(margins) >= 4 else None
        op = ttm.get("operating_margin")
        op_industry = industry.get("operating_margin")
        quality = [
            check("Return on capital (ROIC), 5-year median", roic, "roic", f"above WACC ({wacc:.1%})", roic is not None and roic > wacc, "roic"),
            at_least("ROIC is excellent", roic, 0.15, "roic", "at least 15%", "roic"),
            at_least("ROIC trend over about 5 years", trend, -0.02, "pts", "not falling by over 2 points", "roic"),
            at_most("Gross margin swing in 5 years", swing, 0.06, "pts", "at most 6 points", "moat"),
            check("Operating margin", op, "pct", f"above its industry ({op_industry:.1%})" if op_industry is not None else "above its industry",
                  None if op is None or op_industry is None else op > op_industry, "dupont"),
        ]
        positive = [y["fcf"] for y in recent if y.get("fcf") is not None]
        leverage = ttm.get("net_debt_to_ebitda")
        burning = (ttm.get("ebitda") or 0) <= 0
        coverage = ttm.get("interest_coverage")
        health = [
            check("Net debt to EBITDA", leverage, "x", "below 2.5x", leverage is not None and leverage < 2.5, "financial-health")
            if not burning or (ttm.get("net_debt") or 0) > 0
            else check("Net debt (negative means net cash)", ttm.get("net_debt"), "money", "net cash", True, "financial-health"),
            at_least("Interest coverage", coverage, 5, "x", "at least 5x", "financial-health"),
            at_least("Current ratio", ttm.get("current_ratio"), 1.0, "x", "at least 1.0x", "financial-health"),
            check("Years with positive free cash flow", float(sum(1 for f in positive if f > 0)) if positive else None, "num0",
                  f"all of the last {len(positive)}", all(f > 0 for f in positive), "free-cash-flow"),
        ]

    revenue = cagr([y.get("revenue") for y in years], span)
    eps = cagr([y.get("eps") for y in years], span)
    per_share = cagr([y.get("sales_per_share") for y in years], span)
    growth = [
        at_least(f"Sales growth a year, {span} years", revenue, 0.07, "pct", "at least 7%", "growth"),
        at_least(f"EPS growth a year, {span} years", eps, 0.07, "pct", "at least 7%", "growth"),
        at_least("Sales per share growth a year", per_share, 0.05, "pct", "at least 5%", "sbc"),
        at_least("Expected sales growth, next year", c["analyst"].get("next_year"), 0.05, "pct", "at least 5%", "analyst-estimates"),
    ]
    if not financial:
        roiic = c["incremental"]["roiic"]
        growth.append(check("Return on newly added capital (ROIIC)", roiic, "pct", f"above WACC ({wacc:.1%})",
                            roiic is not None and roiic > wacc, "roiic"))

    a = c["allocation"]
    dollar = c["one_dollar"]
    allocation = [
        at_most("Share count change a year", a["share_change"], 0.005, "pct", "flat or falling", "buybacks"),
        at_most("Stock pay to sales", ttm.get("sbc_to_sales"), 0.05, "pct", "at most 5%", "sbc"),
        at_most("Dividends and buybacks to free cash flow", a["payout_of_fcf"], 1.0, "pct", "at most 100%", "capital-allocation"),
        at_most("Goodwill to total assets", div(ttm.get("goodwill"), ttm.get("total_assets")), 0.35, "pct", "at most 35%", "acquisitions"),
        at_least("Market value created per $1 retained", dollar["ratio"] if dollar else None, 1.0, "x", "at least $1", "one-dollar-test"),
    ]

    v = c["valuation"]
    own_pe, now_pe = med(y.get("pe") for y in recent), c["multiples"]["company"].get("pe")
    primary = c["multiples"].get("primary_vs_peers")
    valuation = [
        at_least("Price compared with weighted model value", v["upside"], 0.0, "pct_signed", "price below value", "dcf"),
        at_least("Margin of safety", v["upside"], 0.25, "pct_signed", "at least 25% upside", "margin-of-safety"),
        check("P/E compared with its own 5-year median", div(now_pe, own_pe), "x", "below 1.0x", div(now_pe, own_pe) is not None and now_pe < own_pe, "pe-ratio"),
        check("Main multiple compared with peers", primary, "x", "below 1.0x of the peer median", primary is not None and primary < 1, "multiples"),
        at_most("PEG ratio", c["anchors"]["peg"], 1.5, "x", "at most 1.5x", "peg"),
    ]
    if v.get("implied_growth") is not None:
        valuation.append(check("Growth the price needs for 10 years", v["implied_growth"], "pct",
                               f"at most the base case ({v['base_growth']:.1%})", v["implied_growth"] <= v["base_growth"], "reverse-dcf"))

    ni5, fcf5, cfo5 = (known(y.get(f) for y in recent) for f in ("net_income", "fcf", "cfo"))
    conversion = sum(fcf5) / sum(ni5) if len(fcf5) == len(ni5) and ni5 and sum(ni5) > 0 else None
    accrual = None
    if ttm.get("net_income") is not None and ttm.get("cfo") is not None and ttm.get("total_assets"):
        accrual = (ttm["net_income"] - ttm["cfo"]) / ttm["total_assets"]
    earnings = [] if financial else [
        at_least("Free cash flow to net income, 5 years", conversion, 0.8, "pct", "at least 80%", "earnings-quality"),
        at_most("Accruals to assets", accrual, 0.0, "pct", "zero or negative", "earnings-quality"),
        at_most("Change in days to collect sales (DSO)", _change(years, "dso"), 0.10, "pct_signed", "up at most 10%", "working-capital"),
        at_most("Change in days of inventory (DSI)", _change(years, "dsi"), 0.10, "pct_signed", "up at most 10%", "working-capital"),
    ]

    x = c["expectations"]
    market = [
        at_least("Change in next-year EPS estimate, 90 days", x["revision_90d"], 0.0, "pct_signed", "not cut", "analyst-estimates"),
        at_least("Earnings beats in the last 4 quarters", x["beats"], 3, "num0", "at least 3", "analyst-estimates"),
        at_most("Short interest, share of float", x["short_float"], 0.05, "pct", "at most 5%", "short-selling"),
        check("Price compared with 200-day average", x["vs_sma200"], "pct_signed", "above it", (x["vs_sma200"] or 0) > 0, "price-trend"),
    ]

    pillars = [
        pillar("quality", "Business quality", "roic", quality),
        pillar("growth", "Growth", "growth", growth),
        pillar("health", "Financial health", "financial-health", health),
        pillar("allocation", "Capital allocation", "capital-allocation", allocation),
        pillar("earnings", "Earnings quality", "earnings-quality", earnings),
        pillar("valuation", "Valuation", "margin-of-safety", valuation),
        pillar("market", "Market expectations", "expectations", market),
    ]
    pillars = [p for p in pillars if p["checks"]]
    scores = [p["score"] for p in pillars if p["score"] is not None]
    return {"overall": round(sum(scores) / len(scores)) if scores else None, "pillars": pillars}


def red_flags(years: list[Row], ttm: Row, allocation: dict[str, Any], financial: bool) -> list[dict[str, str]]:
    flags: list[dict[str, str]] = []

    def flag(title: str, detail: str, learn: str) -> None:
        flags.append({"title": title, "detail": detail, "learn": learn})

    last = years[-1]
    change = allocation["share_change"]
    if change is not None and change > 0.04:
        flag("Heavy dilution", f"The share count grew {change:.1%} a year, so each share owns less of the business.", "sbc")
    if (ttm.get("equity") or 0) < 0:
        flag("Negative equity", "Liabilities exceed assets on the books. Often from large buybacks, sometimes from losses.", "financial-health")
    if financial:
        return flags

    gaps = [
        y["operating_income"] - y["reported_operating_income"] for y in years[-4:]
        if y.get("operating_income") is not None and y.get("reported_operating_income") is not None
    ]
    normal = sum(y["operating_income"] for y in years[-4:] if y.get("operating_income") is not None)
    if len(gaps) >= 3 and normal > 0 and sum(gaps) > 0.2 * normal:
        flag("Repeated one-off charges", f"Write-downs, legal costs or restructuring took {sum(gaps) / normal:.0%} of operating income over {len(gaps)} years. This page uses the number before those charges.", "earnings-quality")

    growth = last.get("revenue_growth")
    dso, dsi, dpo = (_change(years, f) for f in ("dso", "dsi", "dpo"))
    if dso is not None and dso > 0.15 and (last["dso"] or 0) > 20:
        flag("Customers pay more slowly", f"Days to collect rose {dso:.0%} in a year. This can mean sales are booked aggressively.", "working-capital")
    inventory = _change(years, "inventory")
    if inventory is not None and growth is not None and inventory > growth + 0.10 and (last.get("dsi") or 0) > 20:
        flag("Inventory grows faster than sales", f"Inventory {inventory:+.0%} against sales {growth:+.0%}. Demand may be weaker than planned.", "working-capital")
    if dpo is not None and dpo > 0.25 and (last.get("current_ratio") or 9) < 1:
        flag("Suppliers are paid later", f"Days to pay rose {dpo:.0%} while the current ratio is below 1.", "working-capital")
    if dsi is not None and dsi > 0.25 and (last.get("dsi") or 0) > 20 and not any("Inventory" in f["title"] for f in flags):
        flag("Inventory sits longer", f"Days of inventory rose {dsi:.0%} in a year.", "working-capital")
    if (ttm.get("net_income") or 0) > 0 and ttm.get("fcf") is not None and ttm["fcf"] < 0:
        flag("Profit without cash", "Net income is positive but free cash flow is negative.", "earnings-quality")
    leverage, coverage = ttm.get("net_debt_to_ebitda"), ttm.get("interest_coverage")
    if leverage is not None and leverage > 4:
        flag("High debt", f"Net debt is {leverage:.1f} times EBITDA.", "financial-health")
    if coverage is not None and coverage < 2 and (ttm.get("net_debt") or 0) > 0:
        flag("Thin interest coverage", f"Operating income covers interest only {coverage:.1f} times." if coverage > 0 else "The business has an operating loss, so it cannot pay interest from its profit.", "financial-health")
    sbc = ttm.get("sbc_to_sales")
    if sbc is not None and sbc > 0.12:
        flag("Large stock pay", f"Stock-based pay equals {sbc:.0%} of sales. It is a real cost even though it is not cash.", "sbc")
    if ttm.get("goodwill") and (ttm.get("equity") or 0) > 0 and ttm["goodwill"] > ttm["equity"]:
        flag("Goodwill above equity", "Past acquisitions were expensive relative to the equity base. Watch for write-downs.", "acquisitions")
    if ttm.get("fcf") is not None and ttm["fcf"] < 0 and (ttm.get("liquid_funds") or 0) > 0:
        months = ttm["liquid_funds"] / -ttm["fcf"] * 12
        if months < 24:
            flag("Short cash runway", f"At the current burn rate, cash lasts about {months:.0f} months.", "financial-health")
    return flags


def graham_defensive(years: list[Row], ttm: Row, price: float, usd: float) -> list[dict[str, Any]]:
    """The seven tests for the defensive investor. `usd` converts to dollars for the size test."""
    ten = years[-10:]
    eps = [y.get("eps") for y in ten]
    known_eps = known(eps)
    three = med([sum(known_eps[-3:]) / 3]) if len(known_eps) >= 3 else None
    growth = None
    if len(known_eps) >= 9:
        first = sum(known_eps[:3]) / 3
        growth = three / first - 1 if first > 0 else None
    pe = price / three if three and three > 0 else None
    book = ttm.get("bvps")
    pb = price / book if book and book > 0 else None
    paid = [y for y in ten if (y.get("dividends") or 0) < 0]
    size = ttm.get("revenue")
    working = None
    if ttm.get("current_assets") is not None and ttm.get("current_liabilities") is not None and ttm.get("long_term_debt") is not None:
        net_current = ttm["current_assets"] - ttm["current_liabilities"]
        working = ttm["long_term_debt"] / net_current if net_current > 0 else 99.0
    n = len(ten)
    return [
        at_least("Large enough (sales in dollars)", size * usd if size else None, 1e9, "money_usd", "at least $1B, today's version of his size test", "graham-defensive"),
        at_least("Current ratio", ttm.get("current_ratio"), 2.0, "x", "at least 2.0x", "graham-defensive"),
        check("Long-term debt to net current assets", working, "x", "at most 1.0x", working is not None and working <= 1, "graham-defensive"),
        check(f"Profitable years out of {n}", float(sum(1 for e in known_eps if e > 0)) if known_eps else None, "num0", "every year, for 10 years",
              n >= 10 and len(known_eps) == n and all(e > 0 for e in known_eps), "graham-defensive"),
        check(f"Dividend years out of {n}", float(len(paid)), "num0", "every year (he asked for 20)", len(paid) == n and n >= 10, "graham-defensive"),
        at_least("EPS growth over about 10 years", growth, 0.33, "pct", "at least 33%, on 3-year averages", "graham-defensive"),
        at_most("Price to 3-year average earnings", pe, 15, "x", "at most 15x", "graham-defensive"),
        check("Price to book", pb, "x", "at most 1.5x, or P/E times P/B at most 22.5", pb is not None and (pb <= 1.5 or (pe is not None and pe * pb <= 22.5)), "graham-number"),
    ]


def moat_evidence(years: list[Row], ttm: Row, wacc: float, industry: dict[str, Any]) -> dict[str, Any]:
    rows = [y for y in years if y.get("roic") is not None]
    light = sum(1 for y in years if y.get("capital_light"))
    above = sum(1 for y in rows if y["roic"] > wacc) + light
    measured = len(rows) + light
    margin = med(y.get("nopat_margin") for y in years[-5:])
    turnover = med(y.get("capital_turnover") for y in years[-5:])
    lean = None
    if margin is not None and turnover is not None and rows and med(y["roic"] for y in rows[-5:]) > wacc:
        if margin >= 0.15 and turnover < 2.5:
            lean = "High margin and lower turnover point to a consumer advantage: brand, habit, or switching costs."
        elif margin < 0.10 and turnover >= 2:
            lean = "Low margin and high turnover point to a production advantage: scale, process, or cost."
        else:
            lean = "Both margin and turnover contribute, so the advantage may come from more than one source."
    share = above / measured if measured else 0
    verdict = "Not enough data"
    if measured >= 4:
        verdict = "Strong evidence" if share >= 0.9 and measured >= 7 else "Some evidence" if share >= 0.6 else "Little evidence"
    return {
        "verdict": verdict, "years_above_wacc": above, "years_measured": measured, "capital_light_years": light,
        "nopat_margin": margin, "capital_turnover": turnover, "lean": lean,
        "gross_margin": ttm.get("gross_margin"), "industry_gross_margin": industry.get("gross_margin"),
        "operating_margin": ttm.get("operating_margin"), "industry_operating_margin": industry.get("operating_margin"),
    }
