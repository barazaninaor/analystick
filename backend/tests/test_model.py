"""Offline tests: made-up companies, no network."""

import pytest

from app import analysis, fundamentals as f, reference, scoring, sources, valuation as v
from app.util import cagr, clean, parse_number


@pytest.fixture(autouse=True)
def bundled_reference(monkeypatch):
    monkeypatch.setattr(reference, "_live", lambda name, ttl, load: reference._snapshot(name))


def assumptions(**changes):
    return {
        "revenue": 1000.0, "growth_1": 0.08, "growth_2": 0.07, "growth_limit": 0.3, "terminal_growth": 0.03,
        "margin_now": 0.2, "margin_target": 0.2, "margin_bear": 0.16, "tax_now": 0.25, "tax_target": 0.25,
        "sales_to_capital": 2.0, "wacc": 0.09, "wacc_mature": 0.09, "ronic": 0.12, "invested_capital": 500.0,
        "cash": 100.0, "other_assets": 0.0, "debt": 200.0, "minority": 0.0, "shares": 100.0, **changes,
    }


def test_dcf_matches_growing_perpetuity():
    """With constant growth and consistent reinvestment the DCF must equal NOPAT x (1 - g/ROIC) / (WACC - g)."""
    g, tax, margin = 0.03, 0.25, 0.2
    ronic = 0.12
    # Sales to capital that gives exactly RONIC on every new dollar of capital.
    a = assumptions(growth_path=[g] * 10, sales_to_capital=ronic * (1 + g) / (margin * (1 - tax)) / (1 + g) , ronic=ronic)
    result = v.run_dcf(a)
    nopat = 1000 * (1 + g) * margin * (1 - tax)
    reinvestment = 1000 * g / a["sales_to_capital"]
    expected = (nopat - reinvestment) / (0.09 - g)
    assert result["pv_explicit"] + result["terminal_pv"] == pytest.approx(expected, rel=0.02)
    assert result["equity_value"] == pytest.approx(result["enterprise_value"] - 100)


def test_growth_adds_nothing_when_return_equals_cost():
    low = v.run_dcf(assumptions(ronic=0.09, terminal_growth=0.0, growth_path=[0.0] * 10))
    high = v.run_dcf(assumptions(ronic=0.09, terminal_growth=0.03, growth_path=[0.0] * 10))
    assert high["terminal_fcff"] / 0.06 == pytest.approx(low["terminal_fcff"] / 0.09 * 1.03, rel=1e-9)


def test_reverse_dcf_round_trip():
    a = assumptions()
    price = v.run_dcf({**a, "growth_path": [0.11] * 10})["value_per_share"]
    assert v.reverse_dcf(a, price)["implied_growth"] == pytest.approx(0.11, abs=1e-6)


def test_dcf_rejects_impossible_inputs():
    for bad in ({"wacc": 0.03}, {"wacc_mature": 0.03}, {"ronic": 0.02}, {"sales_to_capital": 0}):
        with pytest.raises(ValueError):
            v.run_dcf(assumptions(**bad))


def test_scenarios_are_ordered():
    cases = v.scenarios(assumptions())
    assert cases["bear"]["value_per_share"] < cases["base"]["value_per_share"] < cases["bull"]["value_per_share"]


def test_growth_path_limits():
    path = v.growth_path(0.8, 0.6, 0.03, 0.12)
    assert path[:2] == [0.8, 0.6] and path[2] == pytest.approx(0.15) and path[-1] == 0.03 and len(path) == 10
    recovering = v.growth_path(-0.05, -0.03, 0.03)
    assert recovering[4] == pytest.approx(0.03) and recovering == sorted(recovering)


def test_price_to_book_is_one_when_roe_equals_cost():
    assert v.justified_pb(0.1, 0.1, 0.03) == pytest.approx(1)


def test_beta_is_relevered():
    c = v.cost_of_capital(industry="Semiconductors", country="Israel", market_cap=100, debt=50, coverage=10, tax=0.25, observed_beta=None)
    assert c["beta"] == pytest.approx(min(2.5, c["unlevered_beta"] * (1 + 0.75 * 0.5)))
    assert c["erp"] > 0.05 and c["weight_equity"] == pytest.approx(2 / 3)


def test_trailing_year_skips_a_half_filled_quarter():
    full = {"revenue": 10.0, "net_income": 2.0, "operating_income": 3.0, "total_assets": 50.0}
    ends = ["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31"]
    q = {e: dict(full) for e in ends} | {"2026-03-31": {"revenue": 99.0}}
    ttm = f.trailing_year(q, {"period": "2024-12-31", **full})
    assert ttm["period"] == "2025-12-31" and ttm["revenue"] == 40


def test_merge_aligns_adr_shares_and_repairs_scale():
    yahoo = {"2024-12-31": {"revenue": 100.0, "net_income": 50.0, "shares": 5.0, "eps": 10.0}}
    sec = {
        "2023-12-31": {"revenue": 90.0, "net_income": 50.0, "shares": 0.025, "eps": 2.0},  # tagged in thousands
        "2024-12-31": {"revenue": 100.0, "net_income": 50.0, "shares": 25.0, "eps": 2.0},
    }
    rows = f.merge_years(yahoo, sec)
    assert [r["period"] for r in rows] == ["2023-12-31", "2024-12-31"]
    assert rows[0]["shares"] == pytest.approx(5) and rows[0]["eps"] == pytest.approx(10)


def test_merge_drops_filings_with_another_sales_definition():
    yahoo = {"2024-12-31": {"revenue": 100.0, "net_income": 5.0}}
    sec = {"2023-12-31": {"revenue": 60.0, "net_income": 5.0}, "2024-12-31": {"revenue": 65.0, "net_income": 5.0}}
    assert len(f.merge_years(yahoo, sec)) == 1


def test_sec_parser_uses_latest_filing_and_adjusts_for_splits():
    def fact(end, val, filed, start=None):
        row = {"end": end, "val": val, "filed": filed, "form": "10-K"}
        return {**row, "start": start} if start else row

    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            fact("2020-12-31", 90, "2021-02-01", "2020-01-01"), fact("2020-12-31", 100, "2022-02-01", "2020-01-01"),
            fact("2020-12-31", 30, "2021-02-01", "2020-10-01"),
        ]}},
        "NetIncomeLoss": {"units": {"USD": [fact("2020-12-31", 10, "2021-02-01", "2020-01-01")]}},
        "EarningsPerShareDiluted": {"units": {"USD/shares": [fact("2020-12-31", 4, "2021-02-01", "2020-01-01")]}},
        "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [fact("2020-12-31", 7, "2021-02-01", "2020-01-01")]}},
        "Assets": {"units": {"USD": [fact("2020-12-31", 500, "2021-02-01"), fact("2020-06-30", 400, "2021-02-01")]}},
    }}}
    parsed = sources.parse_company_facts(facts, [{"date": "2021-06-01", "ratio": 2.0}])
    assert parsed["currency"] == "USD" and list(parsed["annual"]) == ["2020-12-31"]
    year = parsed["annual"]["2020-12-31"]
    assert (year["revenue"], year["eps"], year["capex"], year["total_assets"]) == (100, 2, -7, 500)


def test_enrich_ratios():
    row = f.enrich({
        "period": "2024-12-31", "revenue": 200.0, "cogs": 100.0, "operating_income": 40.0, "pretax_income": 40.0, "tax": 10.0,
        "net_income": 30.0, "equity": 100.0, "debt": 50.0, "cash": 30.0, "receivables": 20.0, "inventory": 10.0,
        "payables": 5.0, "cfo": 45.0, "capex": -15.0, "da": 10.0, "shares": 10.0,
    }, None, [])
    assert row["roic"] == pytest.approx(30 / 120) and row["roic"] == pytest.approx(row["nopat_margin"] * row["capital_turnover"])
    assert row["ccc"] == pytest.approx(36.5 + 36.5 - 18.25) and row["fcf"] == 30 and row["net_debt"] == 20


def test_enrich_survives_missing_data():
    row = f.enrich({"period": "2024-12-31", "revenue": 5.0}, None, [])
    assert row["roic"] is None and row["ccc"] is None and row["fcf"] is None


@pytest.mark.parametrize("flows,stage", [((-1, -1, 1), "Introduction"), ((1, -1, 1), "Growth"), ((1, -1, -1), "Maturity"), ((-1, 1, -1), "Decline"), ((1, 1, -1), "Shake-out")])
def test_life_cycle(flows, stage):
    assert f.life_cycle(dict(zip(("cfo", "cfi", "cff"), flows)))["stage"] == stage


def test_pillar_ignores_missing_checks():
    p = scoring.pillar("x", "X", "dcf", [
        scoring.at_least("a", 1, 0, "num", "", "dcf"), scoring.at_least("b", None, 0, "num", "", "dcf"), scoring.at_most("c", 5, 1, "num", "", "dcf"),
    ])
    assert (p["passed"], p["rated"], p["score"]) == (1, 2, 50)


def test_payment_network_is_not_a_bank():
    assert analysis.is_financial("Banks - Regional", {})
    assert not analysis.is_financial("Credit Services", {"total_assets": 100, "revenue": 40})
    assert analysis.is_financial("Credit Services", {"total_assets": 500, "revenue": 40})
    assert not analysis.is_financial("Insurance Brokers", {})


def test_adr_factor():
    assert analysis.share_factor(5.0, 25.0, "Taiwan", "TSM") == pytest.approx(0.2)
    assert analysis.share_factor(98.0, 100.0, "Taiwan", "TSM") == 1
    assert analysis.share_factor(20.0, 10.0, "United States", "XYZ") == 1


def test_helpers():
    assert parse_number("5.2B") == 5.2e9 and parse_number("12.5%") == 0.125 and parse_number("-") is None
    assert cagr([100, 110, 121], 2) == pytest.approx(0.1) and cagr([-1, 5], 1) is None
    assert clean({"a": float("nan"), "b": [float("inf"), 1]}) == {"a": None, "b": [None, 1]}


def test_every_yahoo_industry_maps_to_a_known_row():
    table = reference.industries()
    assert {name for name in reference.INDUSTRY_MAP.values() if name not in table} == set()
