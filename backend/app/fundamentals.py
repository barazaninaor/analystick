"""Turn raw statements into one clean table per fiscal year plus the ratios built on it.

Conventions: money is in the currency the share trades in, outflows are negative,
ratios are fractions (0.12 = 12%), and a value that cannot be computed is None.
"""

from __future__ import annotations

from bisect import bisect_right
from datetime import date
from typing import Any

from .util import add, cagr, clamp, div, known, mean, med

Row = dict[str, Any]
FLOWS = (
    "revenue", "cogs", "gross_profit", "rnd", "sga", "operating_income", "reported_operating_income", "interest_expense",
    "pretax_income", "tax", "net_income", "eps", "cfo", "capex", "da", "sbc", "dividends",
    "buybacks", "issuance", "acquisitions", "cfi", "cff",
)
STOCKS = (
    "cash", "cash_and_sti", "receivables", "inventory", "current_assets", "ppe", "goodwill",
    "intangibles", "total_assets", "payables", "current_liabilities", "debt", "long_term_debt",
    "current_debt", "total_liabilities", "equity", "minority", "preferred", "lt_investments",
)
MAX_YEARS = 12
STATUTORY_TAX = 0.25
RND_LIFE = 5


def _days(a: str, b: str) -> int:
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def _repair_shares(sec: dict[str, dict]) -> dict[str, dict]:
    """Some filings tag the share count in thousands or millions. EPS shows the true scale."""
    out = {}
    for end, values in sec.items():
        values = dict(values)
        eps, profit, shares = values.get("eps"), values.get("net_income"), values.get("shares")
        if eps and profit and profit / eps > 0:
            implied = profit / eps
            if abs(eps) >= 0.05 and (not shares or not 0.2 < shares / implied < 5):
                values["shares"] = implied
        out[end] = values
    return out


def _match_share_basis(yahoo: dict[str, dict], sec: dict[str, dict] | None) -> dict[str, dict]:
    """Yahoo may count ADRs where the filing counts ordinary shares. Align the filing to Yahoo."""
    ratios = [
        y["shares"] / s["shares"]
        for end, s in (sec or {}).items() for other, y in yahoo.items()
        if y.get("shares") and s.get("shares") and _days(end, other) <= 12
    ]
    ratio = med(ratios)
    if ratio is None or 0.67 < ratio < 1.5:
        return sec or {}
    return {
        end: {k: v * ratio if k == "shares" else v / ratio if k == "eps" else v for k, v in values.items()}
        for end, values in (sec or {}).items()
    }


def merge_years(yahoo: dict[str, dict], sec: dict[str, dict] | None) -> list[Row]:
    """Yahoo has 4-5 standardized years; SEC filings extend them back and fill gaps."""
    sec = _match_share_basis(yahoo, _repair_shares(sec or {}))
    revenue_ratio = med(
        div(y.get("revenue"), s.get("revenue")) for end, s in sec.items() for other, y in yahoo.items() if _days(end, other) <= 12
    )
    if revenue_ratio is not None and not 0.95 <= revenue_ratio <= 1.05:
        sec = {}  # the two sources define sales differently, so the years cannot be joined
    rows: dict[str, Row] = {
        end: {"period": end, "source": "Yahoo", **values}
        for end, values in yahoo.items()
        if "net_income" in values or "revenue" in values
    }
    for end, values in (sec or {}).items():
        match = next((e for e in rows if _days(e, end) <= 12), None)
        if match:
            for key, value in values.items():
                rows[match].setdefault(key, value)
        else:
            rows[end] = {"period": end, "source": "SEC", **values}
    ordered = [rows[end] for end in sorted(rows)]
    # A changed fiscal year end leaves two periods close together; keep the later one.
    result: list[Row] = []
    for row in ordered:
        if result and _days(result[-1]["period"], row["period"]) < 300:
            result.pop()
        result.append(row)
    return result[-MAX_YEARS:]


def trailing_year(quarterly: dict[str, dict], last_annual: Row | None) -> Row | None:
    """Sum of the last four quarters with the latest balance sheet."""
    # A quarter reported days ago can be half filled at the source; wait until it is complete.
    needed = [k for k in ("revenue", "net_income", "operating_income") if not last_annual or k in last_annual]
    ends = [e for e in sorted(quarterly) if all(k in quarterly[e] for k in needed)]
    if last_annual and (not ends or ends[-1] <= last_annual["period"] or _days(ends[-1], last_annual["period"]) <= 12):
        return {**last_annual, "is_ttm": True}
    if len(ends) < 4 or _days(ends[-1], ends[-4]) > 300:
        return {**last_annual, "is_ttm": True} if last_annual else None
    recent = [quarterly[e] for e in ends[-4:]]
    row: Row = {"period": ends[-1], "source": "Yahoo", "is_ttm": True}
    for field in FLOWS:
        values = [q.get(field) for q in recent]
        if all(v is not None for v in values):
            row[field] = sum(values)
    balances = [e for e in sorted(quarterly) if "total_assets" in quarterly[e]]
    if balances:
        latest = quarterly[balances[-1]]
        row.update({f: latest[f] for f in STOCKS if f in latest})
    elif last_annual:
        row.update({f: last_annual[f] for f in STOCKS if f in last_annual})
    if recent[-1].get("shares") is not None:
        row["shares"] = recent[-1]["shares"]
    # Quarterly cash-flow data is sometimes missing; the last full year is the honest stand-in.
    if last_annual and "cfo" not in row:
        row["cash_flow_from_annual"] = True
        for field in ("cfo", "capex", "da", "sbc", "dividends", "buybacks", "issuance", "acquisitions", "cfi", "cff"):
            if field in last_annual:
                row[field] = last_annual[field]
    for field in ("da", "sbc", "interest_expense", "rnd"):
        if field not in row and last_annual and field in last_annual:
            row[field] = last_annual[field]
    return row


def rescale(rows: list[Row], fx: float, share_factor: float) -> None:
    """Convert to the trading currency and to ADR-equivalent shares."""
    for row in rows:
        for field in (*FLOWS, *STOCKS):
            if row.get(field) is not None:
                row[field] *= fx
        if row.get("shares") is not None:
            row["shares"] *= share_factor
        if row.get("eps") is not None:
            row["eps"] /= share_factor


def tax_rate(row: Row) -> float:
    rate = div(row.get("tax"), row.get("pretax_income"))
    if rate is None or (row.get("pretax_income") or 0) <= 0:
        return STATUTORY_TAX
    return clamp(rate, 0.05, 0.35)


def enrich(row: Row, previous: Row | None, history: list[Row]) -> Row:
    """Add margins, returns, working-capital days and quality ratios to one period."""
    r = row
    revenue, cogs = r.get("revenue"), r.get("cogs")
    if r.get("gross_profit") is None and revenue is not None and cogs is not None:
        r["gross_profit"] = revenue - cogs
    if cogs is None and revenue is not None and r.get("gross_profit") is not None:
        cogs = r["cogs"] = revenue - r["gross_profit"]
    ebit = r.get("operating_income")
    r["ebitda"] = ebit + r["da"] if ebit is not None and r.get("da") is not None else None
    r["fcf"] = add(r["cfo"], r.get("capex")) if r.get("cfo") is not None else None
    r["fcf_after_sbc"] = r["fcf"] - (r.get("sbc") or 0) if r["fcf"] is not None else None
    r["tax_rate"] = tax_rate(r)
    r["nopat"] = ebit * (1 - r["tax_rate"]) if ebit is not None else None

    for name, field in (
        ("gross_margin", "gross_profit"), ("operating_margin", "operating_income"),
        ("ebitda_margin", "ebitda"), ("net_margin", "net_income"), ("fcf_margin", "fcf"),
        ("nopat_margin", "nopat"), ("rnd_to_sales", "rnd"), ("sbc_to_sales", "sbc"),
    ):
        r[name] = div(r.get(field), revenue) if revenue and revenue > 0 else None

    cash = r.get("cash_and_sti", r.get("cash"))
    r["liquid_funds"] = cash
    r["net_debt"] = (r.get("debt") or 0) - (cash or 0) if cash is not None or r.get("debt") is not None else None
    r["invested_capital"] = (
        r["equity"] + (r.get("minority") or 0) + (r.get("preferred") or 0) + (r.get("debt") or 0)
        - (cash or 0) - (r.get("lt_investments") or 0)
        if r.get("equity") is not None
        else None
    )

    # Return on invested capital, on average capital like the ROIC papers.
    ic, prior_ic = r["invested_capital"], (previous or {}).get("invested_capital")
    average_ic = (ic + prior_ic) / 2 if ic is not None and prior_ic is not None else ic
    usable = average_ic is not None and average_ic > 0.02 * (revenue or 0) and average_ic > 0
    r["average_capital"] = average_ic
    r["roic"] = div(r["nopat"], average_ic) if usable else None
    # Suppliers and customers fund the whole operation: the return is not measurable, but it is not bad.
    r["capital_light"] = not usable and average_ic is not None and (r["nopat"] or 0) > 0
    r["capital_turnover"] = div(revenue, average_ic) if usable else None
    tangible = average_ic - (r.get("goodwill") or 0) - (r.get("intangibles") or 0) if average_ic is not None else None
    r["roic_ex_goodwill"] = (
        div(r["nopat"], tangible) if tangible is not None and tangible > 0.05 * (revenue or 0) and tangible > 0 else None
    )
    equity, prior_equity = r.get("equity"), (previous or {}).get("equity")
    average_equity = (equity + prior_equity) / 2 if equity is not None and prior_equity is not None else equity
    r["roe"] = div(r.get("net_income"), average_equity) if average_equity and average_equity > 0 else None

    # R&D treated as an investment written off over five years.
    past = [h.get("rnd") for h in history[-RND_LIFE:]]
    r["roic_rnd_adjusted"] = None
    if r.get("rnd") and len(past) == RND_LIFE and all(p is not None for p in past) and r["nopat"] is not None:
        amortization = sum(past) / RND_LIFE
        # newest past year is 1/5 written off, the oldest fully
        asset = r["rnd"] + sum(p * (1 - (RND_LIFE - i) / RND_LIFE) for i, p in enumerate(past))
        base = (average_ic or 0) + asset
        if base > 0:
            r["roic_rnd_adjusted"] = (r["nopat"] + r["rnd"] - amortization) / base

    r["dso"] = r["receivables"] / revenue * 365 if r.get("receivables") is not None and revenue else None
    r["dsi"] = r["inventory"] / cogs * 365 if r.get("inventory") is not None and cogs else None
    r["dpo"] = r["payables"] / cogs * 365 if r.get("payables") is not None and cogs else None
    r["ccc"] = r["dso"] + r["dsi"] - r["dpo"] if None not in (r["dso"], r["dsi"], r["dpo"]) else None

    r["current_ratio"] = div(r.get("current_assets"), r.get("current_liabilities"))
    interest = r.get("interest_expense")
    r["interest_coverage"] = ebit / abs(interest) if ebit is not None and interest else None
    r["net_debt_to_ebitda"] = div(r["net_debt"], r["ebitda"]) if (r["ebitda"] or 0) > 0 else None
    r["cash_conversion"] = div(r["fcf"], r.get("net_income")) if (r.get("net_income") or 0) > 0 else None
    shares = r.get("shares")
    # Rough funds from operations: gains on property sales are not removed.
    r["ffo_per_share"] = div(r["net_income"] + r["da"], shares) if r.get("net_income") is not None and r.get("da") is not None else None
    r["bvps"] = div(equity, shares)
    r["fcf_per_share"] = div(r["fcf"], shares)
    r["sales_per_share"] = div(revenue, shares)
    if previous and previous.get("revenue") and revenue is not None and previous["revenue"] > 0:
        r["revenue_growth"] = revenue / previous["revenue"] - 1
    else:
        r["revenue_growth"] = None
    r["label"] = "TTM" if r.get("is_ttm") else r["period"][:4]
    return r


def enrich_all(years: list[Row], ttm: Row | None) -> None:
    for i, row in enumerate(years):
        enrich(row, years[i - 1] if i else None, years[:i])
    if ttm and years:
        same = ttm["period"] == years[-1]["period"]
        past = years[:-1] if same else years
        enrich(ttm, past[-1] if past else None, past)
        # against a mid-year base this is not a yearly growth rate
        if not same:
            ttm["revenue_growth"] = None


def attach_prices(years: list[Row], dates: list[str], closes: list[float]) -> None:
    """Price and multiples as they stood at each fiscal year end."""
    for row in years:
        index = bisect_right(dates, row["period"]) - 1
        price = closes[index] if index >= 0 and _days(dates[index], row["period"]) <= 10 else None
        row["price"] = price
        shares, eps = row.get("shares"), row.get("eps")
        cap = price * shares if price and shares else None
        ev = cap + (row["net_debt"] or 0) + (row.get("minority") or 0) if cap else None
        row["pe"] = price / eps if price and eps and eps > 0 else None
        row["p_ffo"] = price / row["ffo_per_share"] if price and (row.get("ffo_per_share") or 0) > 0 else None
        row["ps"] = div(cap, row.get("revenue"))
        row["pb"] = div(cap, row.get("equity")) if (row.get("equity") or 0) > 0 else None
        row["ev_ebitda"] = div(ev, row["ebitda"]) if (row["ebitda"] or 0) > 0 else None


def life_cycle(row: Row) -> dict[str, Any] | None:
    """Dickinson's stages: read from the signs of the three cash flows."""
    cfo, cfi, cff = row.get("cfo"), row.get("cfi"), row.get("cff")
    if cfo is None or cfi is None or cff is None:
        return None
    # Stock pay moves from operating to financing cash flow, as in the Morgan Stanley paper.
    sbc = row.get("sbc") or 0
    signs = (cfo - sbc > 0, cfi > 0, cff + sbc > 0)
    stage = {
        (False, False, True): "Introduction",
        (True, False, True): "Growth",
        (True, False, False): "Maturity",
        (False, True, True): "Decline",
        (False, True, False): "Decline",
    }.get(signs, "Shake-out")
    return {"stage": stage, "cfo": cfo - sbc, "cfi": cfi, "cff": cff + sbc}


def growth_table(years: list[Row]) -> list[dict[str, Any]]:
    out = []
    for label, field in (
        ("Revenue", "revenue"), ("Operating income", "operating_income"), ("EPS (diluted)", "eps"),
        ("Free cash flow", "fcf"), ("Book value per share", "bvps"), ("Share count", "shares"),
    ):
        series = [y.get(field) for y in years]
        out.append({"label": label, **{f"y{n}": cagr(series, n) for n in (1, 3, 5, 10)}})
    return out


def operating_leverage(years: list[Row]) -> float | None:
    """Median of %change in operating income over %change in sales."""
    ratios = []
    for before, after in zip(years, years[1:]):
        e0, e1 = before.get("operating_income"), after.get("operating_income")
        growth = after.get("revenue_growth")
        if e0 and e1 is not None and e0 > 0 and growth is not None and abs(growth) >= 0.02:
            ratios.append(clamp((e1 / e0 - 1) / growth, -10, 10))
    return med(ratios) if len(ratios) >= 3 else None


def incremental_returns(years: list[Row], span: int = 3) -> dict[str, Any]:
    """ROIIC: extra after-tax profit per unit of capital added, over a multi-year window."""
    if len(years) < span + 2:
        return {"roiic": None, "reinvestment_rate": None}
    profit = [y.get("nopat") for y in years]
    capital = [y.get("invested_capital") for y in years]
    roiic = None
    if None not in (profit[-1], profit[-1 - span], capital[-2], capital[-2 - span]):
        added = capital[-2] - capital[-2 - span]
        if added > 0.03 * abs(capital[-2 - span] or 1):
            roiic = (profit[-1] - profit[-1 - span]) / added
    reinvested = None
    window = profit[-span:]
    if None not in (*window, capital[-1], capital[-1 - span]) and sum(window) > 0:
        reinvested = (capital[-1] - capital[-1 - span]) / sum(window)
    return {"roiic": roiic, "reinvestment_rate": reinvested, "span": span}


def capital_allocation(years: list[Row], span: int = 5) -> dict[str, Any]:
    window = years[-span:]
    total = lambda f: sum(known(y.get(f) for y in window)) if known(y.get(f) for y in window) else None  # noqa: E731
    base = years[-span - 1] if len(years) > span else years[0]
    debt_change = (
        window[-1]["debt"] - base["debt"] if window[-1].get("debt") is not None and base.get("debt") is not None else None
    )
    shares = [y.get("shares") for y in years]
    periods = min(span, len(years) - 1)
    buybacks, sbc = total("buybacks"), total("sbc")
    returned = add(total("dividends"), buybacks)
    return {
        "years": len(window),
        "from": window[0]["label"],
        "to": window[-1]["label"],
        "cfo": total("cfo"), "capex": total("capex"), "rnd": total("rnd"),
        "acquisitions": total("acquisitions"), "dividends": total("dividends"),
        "buybacks": buybacks, "issuance": total("issuance"), "sbc": sbc,
        "debt_change": debt_change,
        "share_change": cagr(shares, periods) if periods else None,
        "payout_of_fcf": div(-returned, total("fcf")) if returned is not None and (total("fcf") or 0) > 0 else None,
        "buybacks_to_sbc": div(-buybacks, sbc) if buybacks and sbc else None,
    }


def return_drivers(years: list[Row], price_now: float, ttm: Row, span: int) -> dict[str, Any] | None:
    """Split the price change into sales, margin, share count and multiple."""
    if len(years) <= span:
        return None
    start = years[-1 - span]
    needed = (start.get("price"), start.get("revenue"), start.get("net_income"), start.get("shares"),
              ttm.get("revenue"), ttm.get("net_income"), ttm.get("shares"))
    if any(v is None or v <= 0 for v in needed):
        return None
    years_held = _days(start["period"], date.today().isoformat()) / 365.25
    rate = lambda ratio: ratio ** (1 / years_held) - 1  # noqa: E731
    eps0, eps1 = start["net_income"] / start["shares"], ttm["net_income"] / ttm["shares"]
    return {
        "from": start["period"],
        "years": years_held,
        "price": rate(price_now / start["price"]),
        "sales": rate(ttm["revenue"] / start["revenue"]),
        "margin": rate((ttm["net_income"] / ttm["revenue"]) / (start["net_income"] / start["revenue"])),
        "shares": rate(start["shares"] / ttm["shares"]),
        "multiple": rate((price_now / eps1) / (start["price"] / eps0)),
        "pe_start": start["price"] / eps0,
        "pe_now": price_now / eps1,
    }


def lynch_category(years: list[Row], sector: str | None) -> dict[str, str]:
    """Peter Lynch's six groups, approximated from the numbers."""
    eps = [y.get("eps") for y in years]
    growth = cagr([y.get("revenue") for y in years], min(5, len(years) - 1)) if len(years) > 1 else None
    losses = sum(1 for e in eps[-5:] if e is not None and e <= 0)
    margins = known(y.get("operating_margin") for y in years)
    spread = (max(margins) - min(margins)) if len(margins) >= 5 else 0
    cyclical_sector = sector in {"Energy", "Basic Materials"}
    if losses and eps and eps[-1] is not None and eps[-1] > 0 and losses >= 2:
        return {"name": "Turnaround", "why": f"{losses} loss-making years in the last five, now profitable"}
    if losses >= 3:
        return {"name": "Unprofitable", "why": "Mostly losses, so Lynch would ask how long the cash lasts"}
    if cyclical_sector or (spread > 0.15 and mean(margins) and spread > 1.2 * abs(mean(margins) or 1)):
        return {"name": "Cyclical", "why": "Profit margins swing widely with the business cycle"}
    if growth is not None and growth >= 0.18:
        return {"name": "Fast grower", "why": f"Sales compounded at {growth:.0%} a year"}
    if growth is not None and growth >= 0.05:
        return {"name": "Stalwart", "why": f"Sales compounded at {growth:.0%} a year, a solid middle speed"}
    if growth is not None:
        return {"name": "Slow grower", "why": f"Sales compounded at only {growth:.0%} a year"}
    return {"name": "Unclassified", "why": "Not enough history"}
