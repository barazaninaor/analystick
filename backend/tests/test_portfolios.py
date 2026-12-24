import numpy as np
import pandas as pd
import pytest

from app import portfolios as P
from app.portfolio_list import ASSETS, GROUPS, PORTFOLIOS

REPORT = {p["id"]: p for p in P.report()["portfolios"]}


def test_list_is_complete():
    assert len(REPORT) == len(PORTFOLIOS) >= 30
    assert {p["group"] for p in PORTFOLIOS} == {g["id"] for g in GROUPS}
    for p in PORTFOLIOS:
        assert sum(p["weights"].values()) == pytest.approx(100), p["id"]
        assert set(p["weights"]) <= set(ASSETS)
    assert set(P.data()["assets"]) == set(ASSETS)
    assert {s for p in PORTFOLIOS for s in p["weights"]} | {P.BENCHMARK, P.CASH} == set(ASSETS)


def test_groups_do_what_they_promise():
    by = lambda group, key, kind="funds": [p["stats"][key] for p in REPORT.values() if p["group"] == group and p["kind"] == kind]
    assert max(by("low", "average_correlation")) < 0.35 < 0.65 < min(by("high", "average_correlation"))
    assert max(by("solid", "volatility")) < 0.12 < min(by("aggressive", "volatility"))
    assert max(by("low", "average_correlation", "stocks")) + 0.15 < min(by("high", "average_correlation", "stocks"))
    assert max(by("solid", "volatility", "stocks")) < 0.14 < min(by("aggressive", "volatility", "stocks"))
    for kind in ("funds", "stocks"):
        assert min(by("income", "yield", kind)) > 0.035 > max(by("dividend", "yield", kind))


def test_stock_portfolios_have_every_size_for_every_goal():
    sizes = {(p["group"], len(p["holdings"])) for p in REPORT.values() if p["kind"] == "stocks"}
    assert sizes == {(g["id"], n) for g in GROUPS for n in (5, 10, 15, 20)}
    assert {p["kind"] for p in REPORT.values()} == {"funds", "stocks"}


def test_yield_stretch_pays_the_most():
    assert max(REPORT.values(), key=lambda p: p["stats"]["yield"])["id"] == "yield-stretch"


def test_statistics_by_hand():
    levels = np.array([100, 110, 99, 108.9])
    result = P.describe(levels)
    moves = [0.1, -0.1, 0.1]
    assert result["volatility"] == pytest.approx(np.std(moves, ddof=1) * 12**0.5)
    assert result["worst_fall"] == pytest.approx(-0.1)
    assert result["cagr"] == pytest.approx(1.089**4 - 1)
    a, b = np.array([1, 2, 3, 5.0]), np.array([2, 1, 4, 3.0])
    expected = ((a - a.mean()) * (b - b.mean())).sum() / (((a - a.mean()) ** 2).sum() * ((b - b.mean()) ** 2).sum()) ** 0.5
    assert P.correlation(np.column_stack([a, b]))[0][1] == pytest.approx(expected, abs=1e-3)
    assert P.correlation(np.column_stack([a, np.zeros(4)]))[0][1] is None


def test_rebalancing_once_a_year():
    returns = np.zeros((13, 2))
    returns[0, 0] = 1.0  # 50 becomes 100, so 150 in total
    returns[12, 0] = 1.0  # after the reset each part is 75
    assert P.grow(np.array([0.5, 0.5]), returns)[-1] == pytest.approx(2.25)


def test_income_ignores_moving_dates_and_one_time_payments():
    dates = pd.to_datetime(["2019-02-28", "2019-05-30", "2019-08-30", "2019-11-29"])
    paid = pd.Series({d + pd.DateOffset(years=y, days=y % 3): 1.1**y for y in range(8) for d in dates})
    paid[pd.Timestamp("2026-07-01")] = 50.0
    rate, growth = P.income(paid.sort_index(), 100, "2026-12")
    assert growth == pytest.approx(0.1, abs=0.002)
    assert rate == pytest.approx(4 * (1.1**7 + 1.1**6) / 2 / 100, rel=0.01)
    assert P.income(pd.Series(dtype=float, index=pd.DatetimeIndex([])), 100, "2026-12") == (0.0, None)


def test_unfinished_month_is_left_out():
    series = pd.Series([1.0, 2, 3], index=pd.to_datetime(["2026-10-30", "2026-11-30", "2026-12-10"]))
    assert P.last_month(pd.Timestamp("2026-12-24")) == "2026-11"
    assert list(P.month_ends(series, "2026-11")) == [1, 2]


def test_compare(monkeypatch):
    dates = pd.bdate_range("2020-01-01", "2026-06-30")
    steps = np.random.default_rng(1).normal(0, 0.01, (len(dates), 2))
    prices = {"A": steps[:, 0], "B": steps[:, 1], "TWIN": steps[:, 0]}
    monkeypatch.setattr(P, "_history", lambda s: pd.Series(np.exp(np.cumsum(prices[s])), index=dates) if s in prices else None)
    result = P.compare(["A", "TWIN", "B"], "daily", 3, 12)
    assert result["correlation"][0][1] == 1 and abs(result["correlation"][0][2]) < 0.15
    assert result["count"] == 756 and result["rolling"]["b"] == "TWIN"
    assert {p["value"] for p in result["rolling"]["points"]} == {1}
    assert P.compare(["A", "B"], "monthly", 5, 36)["count"] == 60
    partly = P.compare(["A", "NOPE", "B"], "daily", 3, 12)
    assert partly["symbols"] == ["A", "B"] and partly["missing"] == ["NOPE"]
    with pytest.raises(P.sources.NotFound):
        P.compare(["A", "NOPE"], "daily", 3, 12)
