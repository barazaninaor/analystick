"""Cost of capital, DCF, reverse DCF and the simpler value anchors.

The DCF follows the course decks in /docs: free cash flow to the firm, a
representative (terminal) year in which growth must be paid for
(reinvestment = g / RONIC), and a bridge from operations to equity.
"""

from __future__ import annotations

import math
from typing import Any

from . import reference
from .util import cagr, clamp, div, known, mean, med

YEARS = 10
Row = dict[str, Any]


# ------------------------------------------------------------- cost of capital


def rating_for(coverage: float | None) -> dict[str, Any]:
    table = sorted(reference.ratings(), key=lambda r: r["above"])
    if coverage is None:  # no interest expense: treated as a solid single-A borrower
        row = next((r for r in table if r["rating"].startswith("A2")), table[-1])
        return {**row, "assumed": True}
    chosen = table[0]
    for row in table:
        if coverage >= row["above"]:
            chosen = row
    return {**chosen, "assumed": False}


def cost_of_capital(
    *, industry: str | None, country: str | None, market_cap: float, debt: float,
    coverage: float | None, tax: float, observed_beta: float | None, equity_only: bool = False,
) -> dict[str, Any]:
    profile = reference.industry_profile(industry)
    premiums = reference.country_premiums()
    rf = reference.risk_free()
    erp = premiums.get(country or "", premiums["United States"])
    unlevered = profile.get("unlevered_beta") or 0.9
    leverage = clamp(debt / market_cap, 0, 3) if market_cap > 0 else 0
    # Banks and insurers: debt is raw material, so the industry's own levered beta is used.
    if equity_only:
        leverage = profile.get("debt_to_equity") or leverage
    beta = clamp(unlevered * (1 + (1 - tax) * leverage), 0.4, 2.5)
    cost_equity = rf["rate"] + beta * erp
    rating = rating_for(coverage)
    cost_debt = rf["rate"] + rating["spread"]
    weight_equity = market_cap / (market_cap + debt) if market_cap + debt > 0 else 1.0
    wacc = weight_equity * cost_equity + (1 - weight_equity) * cost_debt * (1 - tax)
    return {
        "risk_free": rf["rate"], "risk_free_date": rf["date"], "erp": erp,
        "erp_country": country if country in premiums else "United States",
        "industry": profile["name"], "unlevered_beta": unlevered, "beta": beta,
        "observed_beta": observed_beta, "debt_to_equity": leverage, "cost_of_equity": cost_equity,
        "interest_coverage": coverage, "rating": rating["rating"], "rating_assumed": rating["assumed"],
        "credit_spread": rating["spread"], "cost_of_debt": cost_debt, "tax": tax,
        # Large, mature companies drift toward average risk (beta 1), so the rate used for the far future does too.
        "mature_wacc": weight_equity * (rf["rate"] + (1 + beta) / 2 * erp) + (1 - weight_equity) * cost_debt * (1 - tax),
        "after_tax_cost_of_debt": cost_debt * (1 - tax), "weight_equity": weight_equity,
        "weight_debt": 1 - weight_equity, "wacc": wacc, "industry_wacc": profile.get("wacc"),
    }


# ------------------------------------------------------------------------- DCF


def growth_limit(revenue_usd: float) -> float:
    """Base rates: the larger the company, the rarer fast growth. Points above the long-run rate in year 3."""
    return 0.30 if revenue_usd < 5e9 else 0.20 if revenue_usd < 50e9 else 0.12


def growth_path(first: float, second: float, terminal: float, limit: float | None = None) -> list[float]:
    """Two years near analyst expectations, then a fade to the terminal rate.

    Shrinking companies stabilize by year five. Fast growers are capped by base rates,
    because high growth rarely persists.
    """
    steps = 3 if second < terminal else YEARS - 2
    path = [first, second]
    for step in range(1, YEARS - 1):
        growth = second + (terminal - second) * min(step / steps, 1)
        if limit is not None:
            growth = min(growth, terminal + limit * 0.85 ** (step - 1))
        path.append(growth)
    path[-1] = terminal
    return path


def run_dcf(a: dict[str, Any]) -> dict[str, Any]:
    """One full valuation from a set of assumptions. Raises ValueError if they make no sense."""
    wacc, terminal = a["wacc"], a["terminal_growth"]
    late = a.get("wacc_mature", wacc)
    if min(wacc, late) <= terminal + 0.005:
        raise ValueError("The discount rate must be clearly above terminal growth.")
    ronic = a["ronic"]
    if terminal > 0 and ronic <= terminal:
        raise ValueError("Return on new capital must be above terminal growth.")
    if a["sales_to_capital"] <= 0:
        raise ValueError("Sales to capital must be positive.")
    path = a.get("growth_path") or growth_path(a["growth_1"], a["growth_2"], terminal, a.get("growth_limit"))
    revenue, capital = a["revenue"], a["invested_capital"]
    rows, total, factor = [], 0.0, 1.0
    for t, growth in enumerate(path, start=1):
        weight = min(t / 5, 1.0)  # margins and taxes reach their target in year five
        margin = a["margin_now"] + (a["margin_target"] - a["margin_now"]) * weight
        tax = a["tax_now"] + (a["tax_target"] - a["tax_now"]) * weight
        previous, revenue = revenue, revenue * (1 + growth)
        ebit = revenue * margin
        nopat = ebit * (1 - tax) if ebit > 0 else ebit
        reinvestment = max(revenue - previous, 0) / a["sales_to_capital"]
        fcff = nopat - reinvestment
        # The rate holds for five years, then moves in equal steps to the mature rate.
        rate = wacc + (late - wacc) * max(t - 5, 0) / 5
        factor /= 1 + rate
        roic = div(nopat, capital) if capital and capital > 0 else None
        capital = capital + reinvestment if capital is not None else None
        total += fcff * factor
        rows.append({
            "year": t, "growth": growth, "revenue": revenue, "margin": margin, "ebit": ebit,
            "nopat": nopat, "reinvestment": reinvestment, "fcff": fcff, "discount_rate": rate, "discount_factor": factor,
            "present_value": fcff * factor, "implied_roic": roic,
        })
    # Representative year: growth costs g / RONIC of profit.
    terminal_nopat = revenue * (1 + terminal) * a["margin_target"] * (1 - a["tax_target"])
    reinvestment_rate = max(terminal, 0) / ronic
    terminal_fcff = terminal_nopat * (1 - reinvestment_rate)
    terminal_value = terminal_fcff / (late - terminal)
    terminal_pv = terminal_value * factor
    enterprise = total + terminal_pv
    equity = enterprise + a["cash"] + a["other_assets"] - a["debt"] - a["minority"]
    return {
        "rows": rows, "pv_explicit": total, "terminal_nopat": terminal_nopat,
        "terminal_reinvestment_rate": reinvestment_rate, "terminal_fcff": terminal_fcff,
        "terminal_value": terminal_value, "terminal_pv": terminal_pv,
        "terminal_share": div(terminal_pv, enterprise) if enterprise > 0 else None,
        "terminal_ev_to_ebit": div(terminal_value, rows[-1]["ebit"]) if rows[-1]["ebit"] > 0 else None,
        "enterprise_value": enterprise, "equity_value": equity,
        "value_per_share": max(equity / a["shares"], 0.0),
        "revenue_cagr": (rows[-1]["revenue"] / a["revenue"]) ** (1 / YEARS) - 1,
    }


def base_assumptions(
    *, years: list[Row], ttm: Row, capital: dict[str, Any], shares: float, sector: str | None,
    industry: str | None, analyst: dict[str, float | None], usd: float,
) -> tuple[dict[str, Any], list[str]]:
    profile = reference.industry_profile(industry)
    notes: list[str] = []
    wacc = capital["wacc"]
    terminal = min(0.03, capital["risk_free"])

    span = min(3, len(years) - 1)
    history = cagr([y.get("revenue") for y in years], span) if span else None
    if analyst.get("next_12m") is not None and analyst.get("next_year") is not None:
        first, second = analyst["next_12m"], analyst["next_year"]
        notes.append("Growth for years 1 and 2 follows analyst revenue estimates, then fades.")
    else:
        first = second = 0.5 * (history if history is not None else terminal) + 0.5 * terminal
        notes.append("No analyst revenue estimates: past growth is pulled halfway to the long-run rate.")
    first, second = clamp(first, -0.3, 0.8), clamp(second, -0.2, 0.6)

    limit = growth_limit(ttm["revenue"] * usd)
    if second > terminal + limit:
        notes.append("Growth after year 2 is limited by base rates: few companies of this size keep growing fast.")

    margins = [y.get("operating_margin") for y in years[-5:]]
    normal = med(margins)
    now = ttm.get("operating_margin")
    industry_margin = profile.get("operating_margin") or 0.1
    if now is None:
        now = normal if normal is not None else industry_margin
    if sector in {"Energy", "Basic Materials"}:
        longer = med([y.get("operating_margin") for y in years[-10:]])
        target = longer if longer is not None and longer > 0 else industry_margin
        notes.append("Cyclical sector: margin returns to its long-run median, not today's level.")
    elif now <= 0.02:
        target = max(industry_margin, 0.05)
        notes.append("Little or no profit today: margin is assumed to reach the industry level, a big assumption.")
    else:
        target = mean([now, normal]) if normal is not None and normal > 0 else now
        notes.append("Target margin is the average of today's margin and the five-year median.")

    # After an unusually good stretch, the bear case returns to the long-run margin.
    decade = med([y.get("operating_margin") for y in years[-10:]])
    stretched = decade is not None and decade > 0 and now > 1.4 * decade and now - decade > 0.05
    if stretched:
        notes.append(f"Today's margin ({now:.0%}) is far above its 10-year median ({decade:.0%}). The bear case returns to that median.")

    own_turnover = div(ttm.get("revenue"), ttm.get("invested_capital"))
    industry_turnover = profile.get("sales_to_capital") or 1.5
    if own_turnover is None or own_turnover <= 0:
        turnover = industry_turnover
        notes.append("Invested capital is negative, so capital needs use the industry average.")
    else:
        turnover = mean([clamp(own_turnover, 0.2, 8), industry_turnover])
    past_roic = med([y.get("roic") for y in years[-5:]])
    late = capital["mature_wacc"]
    ronic = clamp(past_roic if past_roic is not None else late, late, max(0.15, late))

    return {
        "revenue": ttm["revenue"], "growth_1": first, "growth_2": second, "growth_limit": limit,
        "terminal_growth": terminal, "margin_now": now, "margin_target": target,
        "margin_bear": min(target * 0.8, decade) if stretched else target * 0.8,
        "tax_now": ttm["tax_rate"], "tax_target": max(ttm["tax_rate"], 0.21),
        "sales_to_capital": clamp(turnover, 0.2, 6), "wacc": wacc, "wacc_mature": capital["mature_wacc"], "ronic": ronic,
        "invested_capital": ttm.get("invested_capital"), "cash": ttm.get("liquid_funds") or 0.0,
        "other_assets": ttm.get("lt_investments") or 0.0, "debt": ttm.get("debt") or 0.0,
        "minority": (ttm.get("minority") or 0.0) + (ttm.get("preferred") or 0.0), "shares": shares,
    }, notes


def scenario_assumptions(base: dict[str, Any], name: str) -> dict[str, Any]:
    if name == "base":
        return dict(base)
    bear = name == "bear"
    stretch = 0.6 if bear else 1.3
    move = lambda g: g * stretch if g > 0 else (g * 1.4 if bear else g * 0.6)  # noqa: E731
    return {
        **base,
        "growth_1": move(base["growth_1"]) - (0.01 if bear else -0.005),
        "growth_2": move(base["growth_2"]) - (0.01 if bear else -0.005),
        "growth_limit": base["growth_limit"] * (0.7 if bear else 1.3),
        "margin_target": base["margin_bear"] if bear else base["margin_target"] * 1.12,
        "ronic": base["wacc_mature"] if bear else base["ronic"] + 0.05,
    }


PROBABILITY = {"bear": 0.25, "base": 0.5, "bull": 0.25}


def scenarios(base: dict[str, Any]) -> dict[str, Any]:
    result = {name: run_dcf(scenario_assumptions(base, name)) for name in PROBABILITY}
    return {
        name: {
            "probability": PROBABILITY[name], "value_per_share": r["value_per_share"],
            "revenue_cagr": r["revenue_cagr"],
            "margin_target": scenario_assumptions(base, name)["margin_target"],
        }
        for name, r in result.items()
    }


def expected_value(cases: dict[str, Any], price: float) -> dict[str, Any]:
    expected = sum(c["probability"] * c["value_per_share"] for c in cases.values())
    up = cases["bull"]["value_per_share"] / price - 1
    down = cases["bear"]["value_per_share"] / price - 1
    return {
        "value": expected, "upside": expected / price - 1,
        "bull_return": up, "bear_return": down,
        "reward_to_risk": up / -down if down < 0 < up else None,
        # Break-even odds: how often the bull case must happen for the bet to pay.
        "breakeven_probability": -down / (up - down) if down < 0 < up else None,
    }


def sensitivity(base: dict[str, Any]) -> dict[str, Any]:
    def value(**changes: float) -> float | None:
        try:
            return run_dcf({**base, **changes})["value_per_share"]
        except ValueError:
            return None

    waccs = [base["wacc"] + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
    growths = [base["terminal_growth"] + d for d in (-0.01, -0.005, 0, 0.005)]
    margins = [base["margin_target"] * m for m in (0.7, 0.85, 1, 1.15, 1.3)]
    second = [base["growth_2"] + d for d in (-0.06, -0.03, 0, 0.03, 0.06)]
    return {
        "wacc_growth": {
            "columns": waccs, "rows": growths,
            "values": [[value(wacc=w, wacc_mature=base["wacc_mature"] + w - base["wacc"], terminal_growth=g) for w in waccs] for g in growths],
        },
        "margin_growth": {
            "columns": margins, "rows": second,
            "values": [
                [value(margin_target=m, growth_1=base["growth_1"] + (g - base["growth_2"]), growth_2=g) for m in margins]
                for g in second
            ],
        },
    }


def _solve(function: Any, target: float, low: float, high: float) -> float | None:
    """Bisection for an increasing function; None when the target is out of range."""
    try:
        if function(low) > target or function(high) < target:
            return None
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if function(middle) < target else (low, middle)
        return (low + high) / 2
    except ValueError:
        return None


def reverse_dcf(base: dict[str, Any], price: float) -> dict[str, Any]:
    """What must be true for today's price to be fair?"""
    steady = lambda g: run_dcf({**base, "growth_path": [g] * YEARS})["value_per_share"]  # noqa: E731
    margin = lambda m: run_dcf({**base, "margin_target": m, "margin_now": min(base["margin_now"], m)})["value_per_share"]  # noqa: E731
    return {
        "implied_growth": _solve(steady, price, -0.25, 0.6),
        "implied_margin": _solve(margin, price, 0.001, 0.9),
        "base_growth": run_dcf(base)["revenue_cagr"],
        "base_margin": base["margin_target"],
    }


# ----------------------------------------------------- financial companies: P/B


def justified_pb(roe: float, cost_equity: float, growth: float) -> float:
    """P/B = (ROE - g) / (COE - g). Equal to 1 when ROE equals the cost of equity."""
    if cost_equity <= growth:
        raise ValueError("Cost of equity must exceed growth.")
    return max((roe - growth) / (cost_equity - growth), 0.0)


def financial_valuation(years: list[Row], ttm: Row, capital: dict[str, Any], price: float, shares: float) -> dict[str, Any] | None:
    history = known(y.get("roe") for y in years[-5:])
    equity = ttm.get("equity")
    if not history or not equity or equity <= 0:
        return None
    roe = clamp(mean([med(history), ttm.get("roe")]) or 0, -0.1, 0.35)
    cost_equity, growth = capital["cost_of_equity"], min(0.03, capital["risk_free"])
    book = equity / shares
    cases = {}
    for name, shift in (("bear", -0.03), ("base", 0.0), ("bull", 0.02)):
        multiple = justified_pb(roe + shift, cost_equity, growth)
        cases[name] = {"probability": PROBABILITY[name], "value_per_share": multiple * book,
                       "roe": roe + shift, "justified_pb": multiple}
    current = price / book
    return {
        "method": "justified_pb", "book_per_share": book, "current_pb": current, "roe": roe,
        "cost_of_equity": cost_equity, "growth": growth, "scenarios": cases,
        "expected": expected_value(cases, price),
        # Rearranged: the ROE the market is paying for.
        "implied_roe": growth + current * (cost_equity - growth),
    }


# --------------------------------------------------------------- quick anchors


def anchors(years: list[Row], ttm: Row, price: float, shares: float, capital: dict[str, Any], growth: float | None, financial: bool) -> dict[str, Any]:
    eps_three = mean([y.get("eps") for y in years[-3:]])
    book = div(ttm.get("equity"), shares)
    graham = math.sqrt(22.5 * eps_three * book) if eps_three and book and eps_three > 0 and book > 0 else None
    eps = ttm.get("eps")
    net_cash = (ttm.get("liquid_funds") or 0) + (ttm.get("lt_investments") or 0) - (ttm.get("debt") or 0) - (ttm.get("minority") or 0) - (ttm.get("preferred") or 0)
    steady = None
    if financial:
        steady = eps / capital["cost_of_equity"] if eps and eps > 0 else None
    elif ttm.get("nopat") and ttm["nopat"] > 0:
        steady = max((ttm["nopat"] / capital["wacc"] + net_cash) / shares, 0)
    pe = price / eps if eps and eps > 0 else None
    return {
        "graham_number": graham, "eps_three_year": eps_three, "book_per_share": book,
        "steady_state_value": steady,
        "future_growth_share": 1 - steady / price if steady is not None else None,
        "steady_state_pe": 1 / capital["cost_of_equity"],
        "peg": pe / (growth * 100) if pe and growth and growth > 0.01 else None,
        "peg_growth": growth,
    }


def greenblatt(ttm: Row, enterprise_value: float) -> dict[str, Any]:
    """Earnings yield (EBIT/EV) and return on tangible capital (EBIT/(NWC + fixed assets))."""
    ebit = ttm.get("operating_income")
    assets, liabilities = ttm.get("current_assets"), ttm.get("current_liabilities")
    working = None
    if assets is not None and liabilities is not None:
        working = max(assets - (ttm.get("liquid_funds") or 0) - (liabilities - (ttm.get("current_debt") or 0)), 0)
    capital = working + ttm["ppe"] if working is not None and ttm.get("ppe") is not None else None
    return {
        "earnings_yield": div(ebit, enterprise_value) if enterprise_value > 0 else None,
        "return_on_capital": div(ebit, capital) if capital and capital > 0 else None,
        "tangible_capital": capital,
    }
