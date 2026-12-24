import pytest

from app import overview as o


def verdict(upside, agree=2, count=3, confidence="Higher"):
    return {"upside": upside, "value": None if upside is None else 100 * (1 + upside), "confidence": confidence, "agree_up": agree,
            "methods": [{"upside": 0.1 * i, "value": 100 + 10 * i} for i in range(count)]}


def pillars(score):
    return [{"key": k, "score": score} for k in ("quality", "growth", "health")] + [{"key": "valuation", "score": 0}]


@pytest.mark.parametrize("score,upside,agree,answer", [
    (80, 0.4, 3, "yes"), (80, 0.4, 1, "maybe"), (80, 0.0, 2, "maybe"), (80, -0.4, 0, "no"), (80, -0.4, 3, "maybe"),
    (50, 0.4, 3, "maybe"), (20, 0.4, 3, "maybe"), (20, 0.0, 2, "no"), (50, -0.4, 0, "no"),
])
def test_answer_needs_a_good_business_and_a_low_price(score, upside, agree, answer):
    assert o.opportunity(verdict(upside, agree), pillars(score), [])["answer"] == answer


def test_serious_risk_or_low_confidence_removes_the_yes():
    assert o.opportunity(verdict(0.4), pillars(80), [{"title": "High debt"}])["answer"] == "maybe"
    assert o.opportunity(verdict(0.4, confidence="Low"), pillars(80), [])["answer"] == "maybe"
    assert o.opportunity(verdict(0.4), pillars(80), [{"title": "Negative equity"}])["answer"] == "yes"


def test_missing_data_gives_no_answer():
    assert o.opportunity(verdict(None, count=1), pillars(80), [])["answer"] == "unknown"
    assert o.opportunity(verdict(0.4), pillars(None), [])["answer"] == "unknown"


def test_trust_without_a_model_uses_the_middle_method():
    result = o.opportunity(verdict(None), pillars(80), [])
    assert result["value"] == 110 and not result["modelled"] and result["wanted_price"] == pytest.approx(88)


def report(**changes):
    empty = {
        "years": [{}], "ttm": {}, "financial": False, "cost_of_capital": {"wacc": 0.08, "cost_of_equity": 0.09}, "moat": None, "flags": [],
        "allocation": {"share_change": None}, "analysts": {"next_year": None, "estimates": []}, "multiples": {}, "dcf": None,
        "incremental": {"roiic": None}, "ownership": {"short_float": None}, "profile": {"sector": None},
        "verdict": verdict(None, count=0), "scorecard": {"pillars": []},
    }
    return {**empty, **changes}


@pytest.mark.parametrize("financial", [True, False])
def test_missing_numbers_create_no_findings(financial):
    result = o.overview(report(financial=financial))
    assert result["points"] == [] and all(v == [] for v in result["swot"].values())


def test_strong_and_weak_companies_land_on_the_right_side():
    def years(roic, growth, fcf):
        return [{"roic": roic, "revenue": 100 * (1 + growth) ** i, "revenue_growth": growth, "fcf": fcf, "net_income": 10} for i in range(6)]
    strong = o.swot(report(years=years(0.3, 0.12, 12), ttm={"net_debt": -5}))
    weak = o.swot(report(years=years(0.03, -0.05, -2), ttm={"net_debt": 50, "net_debt_to_ebitda": 3.5}))
    assert len(strong["strengths"]) == 4 and strong["weaknesses"] == []
    assert len(weak["weaknesses"]) == 4 and weak["strengths"] == []


def test_general_sector_points_are_marked_and_never_key_points():
    result = o.overview(report(profile={"sector": "Energy"}))
    assert result["swot"]["threats"][0]["general"] and result["points"] == []
