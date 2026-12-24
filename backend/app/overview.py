"""The answer at the top of the page and the SWOT. Fixed rules on the numbers in the report, with no hidden judgment."""

from __future__ import annotations

from typing import Any

from .util import cagr, div, known, med

Row = dict[str, Any]
Point = dict[str, str]
GOOD, WEAK = 60, 40  # average score of the business pillars
GAP = 0.20  # distance from the estimated value that counts as low or high
WANTED_UPSIDE = 0.25
LIMIT = 5
SERIOUS = {"Heavy dilution", "Profit without cash", "High debt", "Thin interest coverage", "Short cash runway"}

# What usually helps and hurts companies in each sector. The page marks these as general, not as findings.
SECTORS: dict[str, tuple[str, str]] = {
    "Technology": ("New uses of software, chips and AI can open new markets.", "Technology changes fast, so today's leader can be replaced."),
    "Communication Services": ("Advertising and viewing keep moving online.", "Users and advertisers can switch, and regulators watch the large platforms."),
    "Healthcare": ("People live longer and need more care.", "Drug prices, approvals and patent endings depend on regulators and courts."),
    "Financial Services": ("Digital services can lower the cost of serving customers.", "A recession brings loan or investment losses, and interest rates move profits."),
    "Consumer Cyclical": ("Spending rises when incomes and confidence grow.", "Customers delay these purchases in a recession."),
    "Consumer Defensive": ("Demand is steady, and emerging markets still grow.", "Store brands and higher input costs press margins."),
    "Industrials": ("Automation and infrastructure spending create demand.", "Orders fall quickly when the economy slows."),
    "Energy": ("Energy demand keeps growing in developing countries.", "Profits follow oil and gas prices, which no company controls."),
    "Basic Materials": ("Construction and electrification need more materials.", "Profits follow commodity prices, which no company controls."),
    "Real Estate": ("Lower interest rates raise property values and cut financing costs.", "Higher interest rates raise financing costs and lower property values."),
    "Utilities": ("Data centers and electric cars raise demand for power.", "Regulators set prices, and high debt makes interest rates important."),
}


def _point(text: str, learn: str) -> Point:
    return {"text": text, "learn": learn}


def _pct(value: float, digits: int = 0) -> str:
    return f"{value:.{digits}%}"


def _roic(value: float) -> str:
    return "over 100%" if value > 1 else _pct(value)


def opportunity(verdict: dict[str, Any], pillars: list[dict[str, Any]], flags: list[dict[str, str]]) -> dict[str, Any]:
    """Two questions, is the business good and is the price low, then a check on how far the answer can be trusted."""
    scores = known(p["score"] for p in pillars if p["key"] in {"quality", "growth", "health"})
    score = sum(scores) / len(scores) if len(scores) >= 2 else None
    methods = verdict["methods"]
    upside, value = verdict["upside"], verdict["value"]
    modelled = upside is not None
    if not modelled and len(methods) >= 2:  # property trusts have no cash-flow model
        upside, value = med(m["upside"] for m in methods), med(m["value"] for m in methods)
    business = None if score is None else "good" if score >= GOOD else "weak" if score < WEAK else "mixed"
    price = None
    if upside is not None:
        agree = verdict["agree_up"] / len(methods) if methods else 0
        price = "low" if upside >= GAP and agree >= 0.5 else "high" if upside <= -GAP and agree <= 0.5 else "fair"

    if business is None or price is None:
        answer, title = "unknown", "The data is not enough for an answer"
    else:
        answer, title = {
            ("good", "low"): ("yes", "Good business, priced below its estimated value"),
            ("mixed", "low"): ("maybe", "The price is low, but the business is mixed"),
            ("weak", "low"): ("maybe", "Cheap, but it can be a value trap"),
            ("good", "fair"): ("maybe", "Good business, but the price is not clearly low"),
            ("mixed", "fair"): ("maybe", "Nothing stands out at this price"),
            ("weak", "fair"): ("no", "Weak business without a clear discount"),
            ("good", "high"): ("no", "Good business, but the price is too high"),
            ("mixed", "high"): ("no", "The price is high for a mixed business"),
            ("weak", "high"): ("no", "Weak business at a high price"),
        }[business, price]
    limits = [f["title"].lower() for f in flags if f["title"] in SERIOUS]
    if verdict["confidence"] == "Low":
        limits.append("low confidence in the estimate")
    if answer == "yes" and limits:
        answer, title = "maybe", "The price looks low, but check the risks first"
    return {
        "answer": answer, "title": title, "business": business, "business_score": round(score) if score is not None else None,
        "price": price, "value": value, "upside": upside, "modelled": modelled,
        "wanted_price": value / (1 + WANTED_UPSIDE) if value and value > 0 else None, "limits": limits,
    }


def swot(r: dict[str, Any]) -> dict[str, list[Point]]:
    """Strengths and weaknesses are inside the company today. Opportunities and threats are about the future, the market and the price."""
    years, ttm, financial = r["years"], r["ttm"], r["financial"]
    recent = years[-5:]
    span = min(5, len(years) - 1)
    good: list[Point] = []
    bad: list[Point] = []
    chances: list[Point] = []
    threats: list[Point] = []

    # ---------------------------------------------------------------- inside
    if financial:
        cost, roe = r["cost_of_capital"]["cost_of_equity"], med(y.get("roe") for y in recent)
        if roe is not None:
            text = f"Earns {_pct(roe, 1)} on equity in a typical year. Shareholders need about {_pct(cost, 1)}."
            if roe > cost + 0.02:
                good.append(_point(text, "roe"))
            elif roe < cost:
                bad.append(_point(text, "roe"))
        cushion = div(ttm.get("equity"), ttm.get("total_assets"))
        if cushion is not None and cushion >= 0.10:
            good.append(_point(f"Equity is {_pct(cushion)} of assets, a thick cushion against losses.", "financial-health"))
        elif cushion is not None and cushion < 0.06:
            bad.append(_point(f"Equity is only {_pct(cushion, 1)} of assets, a thin cushion against losses.", "financial-health"))
    else:
        cost, roic = r["cost_of_capital"]["wacc"], med(y.get("roic") for y in recent)
        if roic is not None:
            text = f"Earns {_roic(roic)} on invested capital in a typical year. The capital costs about {_pct(cost)}."
            if roic > cost + 0.03:
                good.append(_point(text, "roic"))
            elif roic < cost:
                bad.append(_point(text, "roic"))
        margin, usual = ttm.get("operating_margin"), (r["moat"] or {}).get("industry_operating_margin")
        if margin is not None and margin <= 0:
            bad.append(_point("The operating business loses money.", "earnings-quality"))
        elif margin is not None and usual is not None and usual > 0:
            text = f"Operating margin is {_pct(margin, 1)}. Its industry earns {_pct(usual, 1)}."
            if margin > 1.2 * usual:
                good.append(_point(text, "dupont"))
            elif margin < 0.8 * usual:
                bad.append(_point(text, "dupont"))

    sales = cagr([y.get("revenue") for y in years], span) if span >= 3 else None
    if sales is not None and sales >= 0.08:
        good.append(_point(f"Sales grew {_pct(sales)} a year for {span} years.", "growth"))
    elif sales is not None and sales < 0.02:
        bad.append(_point(f"Sales {'grew only' if sales >= 0 else 'fell'} {_pct(abs(sales), 1)} a year for {span} years.", "growth"))

    if not financial:
        flows = [y["fcf"] for y in recent if y.get("fcf") is not None]
        profits = [y["net_income"] for y in recent if y.get("net_income") is not None]
        if len(flows) >= 4 and all(v > 0 for v in flows):
            turned = sum(flows) / sum(profits) if len(profits) == len(flows) and sum(profits) > 0 else None
            extra = f", equal to {_pct(turned)} of profit" if turned is not None and 0.8 <= turned <= 3 else ""
            good.append(_point(f"Free cash flow was positive in each of the last {len(flows)} years{extra}.", "free-cash-flow"))
        elif len(flows) >= 4:
            bad.append(_point(f"Free cash flow was negative in {sum(v <= 0 for v in flows)} of the last {len(flows)} years.", "free-cash-flow"))
        net, leverage = ttm.get("net_debt"), ttm.get("net_debt_to_ebitda")
        if net is not None and net < 0:
            good.append(_point("Has more cash than debt.", "financial-health"))
        elif leverage is not None and leverage < 1.5:
            good.append(_point(f"Debt is low: net debt is {leverage:.1f} times yearly EBITDA.", "financial-health"))
        elif leverage is not None and 3 < leverage <= 4:  # above 4 there is already a red flag
            bad.append(_point(f"Debt is high: net debt is {leverage:.1f} times yearly EBITDA.", "financial-health"))
    shares = r["allocation"]["share_change"]
    if shares is not None and shares <= -0.01:
        good.append(_point(f"The share count falls {_pct(-shares, 1)} a year, so each share owns more of the business.", "buybacks"))
    elif shares is not None and 0.015 < shares <= 0.04:
        bad.append(_point(f"The share count grows {_pct(shares, 1)} a year, so each share owns less of the business.", "sbc"))
    bad = [_point(f"{f['title']}: {f['detail']}", f["learn"]) for f in r["flags"]] + bad

    # --------------------------------------------------------------- outside
    analysts, multiples = r["analysts"], r["multiples"]
    ahead = analysts["next_year"]
    if ahead is not None and ahead >= 0.08:
        chances.append(_point(f"Analysts expect sales to grow {_pct(ahead)} next year.", "analyst-estimates"))
    elif ahead is not None and ahead < 0.02:
        threats.append(_point(f"Analysts expect sales to {'grow only' if ahead >= 0 else 'fall'} {_pct(abs(ahead), 1)} next year.", "analyst-estimates"))
    revision = next((e["revision_90d"] for e in analysts["estimates"] if e["label"] == "Next year"), None)
    if revision is not None and abs(revision) >= 0.03:
        (chances if revision > 0 else threats).append(
            _point(f"Analysts {'raised' if revision > 0 else 'cut'} next year's profit estimate by {_pct(abs(revision))} in 90 days.", "analyst-estimates"))

    reverse = (r["dcf"] or {}).get("reverse") or {}
    needs, base = reverse.get("implied_growth"), reverse.get("base_growth")
    if needs is not None and base is not None:
        text = f"The price needs sales growth of {_pct(needs, 1)} a year for ten years. Our base case is {_pct(base, 1)}."
        if needs > base + 0.02:
            threats.append(_point(text, "reverse-dcf"))
        elif needs < base - 0.02:
            chances.append(_point(text, "reverse-dcf"))
    against = multiples.get("primary_vs_peers")
    if against is not None and abs(against - 1) >= 0.15:
        name = multiples["primary_name"]
        if against < 1:
            chances.append(_point(f"{name} is {_pct(1 - against)} below similar companies.", "multiples"))
        else:
            threats.append(_point(f"{name} is {_pct(against - 1)} above similar companies, so bad news can hurt the price more.", "multiples"))

    if not financial:
        now, usual = ttm.get("operating_margin"), med(y.get("operating_margin") for y in years[-10:])
        if now is not None and usual is not None and usual > 0 and len(years) >= 6:
            text = f"Operating margin is {_pct(now, 1)}, and {_pct(usual, 1)} is usual for this company."
            if now < usual - 0.03:
                chances.append(_point(f"{text} A return to normal would raise profit.", "operating-leverage"))
            elif now > usual + 0.05 and now > 1.3 * usual:
                threats.append(_point(f"{text} A return to normal would cut profit.", "operating-leverage"))
        gross = known(y.get("gross_margin") for y in years[-4:])
        if len(gross) == 4 and gross[-1] < gross[0] - 0.03:
            threats.append(_point(f"Gross margin fell from {_pct(gross[0], 1)} to {_pct(gross[-1], 1)} in three years. This can mean stronger competition or higher costs.", "moat"))
        added = r["incremental"]["roiic"]
        if added is not None and added > cost + 0.03:
            chances.append(_point(f"New investments earned {_roic(added)}, more than the capital costs. Further growth can add value.", "roiic"))
        coverage = ttm.get("interest_coverage")
        if coverage is not None and 2 <= coverage < 4 and (ttm.get("net_debt") or 0) > 0:
            threats.append(_point(f"Operating profit covers interest {coverage:.1f} times. Higher interest rates would hurt.", "financial-health"))
    last = years[-1].get("revenue_growth")
    if last is not None and sales is not None and sales >= 0.08 and last < sales / 2:
        threats.append(_point(f"Growth is slowing: sales changed {last:+.0%} last year, against {_pct(sales)} a year before.", "growth"))
    short = r["ownership"]["short_float"]
    if short is not None and short >= 0.10:
        threats.append(_point(f"{_pct(short)} of the traded shares are sold short. Many investors bet against the company.", "short-selling"))

    result = {"strengths": good, "weaknesses": bad, "opportunities": chances, "threats": threats}
    result = {name: points[:LIMIT] for name, points in result.items()}
    general = SECTORS.get(r["profile"]["sector"] or "")
    if general:
        for name, text in zip(("opportunities", "threats"), general):
            result[name] = [*result[name][: LIMIT - 1], {**_point(text, "swot"), "general": True}]
    return result


def key_points(view: dict[str, list[Point]]) -> list[dict[str, str]]:
    """The first findings of each group. The groups are already ordered by importance."""
    found = {name: [p for p in points if not p.get("general")] for name, points in view.items()}
    picked = [("good", p) for p in found["strengths"][:2]] + [("bad", p) for p in found["weaknesses"][:2]]
    picked += [("good", p) for p in found["opportunities"][:1]] + [("bad", p) for p in found["threats"][:1]]
    return [{**p, "tone": tone} for tone, p in picked]


def overview(report: dict[str, Any]) -> dict[str, Any]:
    view = swot(report)
    return {"opportunity": opportunity(report["verdict"], report["scorecard"]["pillars"], report["flags"]), "swot": view, "points": key_points(view)}
