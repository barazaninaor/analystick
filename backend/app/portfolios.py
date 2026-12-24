"""Model portfolios and correlations.

Same method as Portfolio Visualizer: returns include dividends, correlation is Pearson's on monthly
returns, and volatility is the monthly standard deviation times the square root of twelve.
Run `python -m app.portfolios` to refresh the stored copy.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

from . import cache, sources
from .portfolio_list import ASSETS, GROUPS, PORTFOLIOS, STOCK_INCOME
from .stock_list import STOCKS

LOG = logging.getLogger(__name__)
SNAPSHOT = Path(__file__).with_name("portfolio_snapshot.json")
MONTHS = 120
BENCHMARK, CASH = "SPY", "BIL"
KEY = "portfolios:data:v1"
YEARLY = {"monthly": 12, "daily": 252}
_refreshing = threading.Lock()
_retry_at = 0.0
_reports: dict[str, dict[str, Any]] = {}


# --- data -------------------------------------------------------------------

def last_month(today: date | None = None) -> str:
    """The last month that is complete."""
    return str(pd.Period(today or date.today(), "M") - 1)


def month_ends(series: pd.Series, until: str) -> pd.Series:
    """The last value of every month, up to and including `until`."""
    clean = series.dropna()
    clean = clean.groupby(clean.index.tz_localize(None).to_period("M")).last()
    return clean[clean.index <= pd.Period(until, "M")]


def income(paid: pd.Series, price: float, until: str) -> tuple[float, float | None]:
    """Yield, and dividend growth a year over five years.

    About two years of payments are divided by the time they cover, because payment dates move
    and some funds change from quarterly to monthly. One-time payments, far above the usual
    one, are left out.
    """
    paid = paid[paid > 0]
    paid.index = paid.index.tz_localize(None)
    end = pd.Period(until, "M").end_time
    paid = paid[(paid.index <= end) & (paid.index > end - pd.DateOffset(months=96))]
    paid = paid[paid <= 8 * paid.median()]

    def yearly(at: pd.Timestamp) -> float:
        window = paid[(paid.index <= at) & (paid.index > at - pd.DateOffset(months=26))]
        # every payment belongs to the time since the one before it
        return float(window.iloc[1:].sum()) / ((window.index[-1] - window.index[0]).days / 365.25) if len(window) > 1 else 0.0

    now, before = yearly(end), yearly(end - pd.DateOffset(years=5))
    return now / price if price > 0 else 0.0, (now / before) ** 0.2 - 1 if now > 0 and before > 0 else None


def download(symbols: list[str], until: str) -> dict[str, Any]:
    assets = {}
    for start in range(0, len(symbols), 40):  # in parts, because the free server has little memory
        assets |= _download(symbols[start:start + 40], until)
    return {"month": until, "assets": assets}


def _download(symbols: list[str], until: str) -> dict[str, Any]:
    frame = yf.download(symbols, period="11y", auto_adjust=False, actions=True, progress=False, group_by="column", threads=8)
    assets = {}
    for symbol in symbols:
        total = month_ends(frame["Adj Close"][symbol], until).iloc[-MONTHS - 1:]
        price = month_ends(frame["Close"][symbol], until).iloc[-MONTHS - 1:]
        if len(total) < 37 or str(total.index[-1]) != until or len(total) != (total.index[-1] - total.index[0]).n + 1:
            raise ValueError(f"Incomplete prices for {symbol}")
        paid, growth = income(frame["Dividends"][symbol].dropna(), float(price.iloc[-1]), until)
        assets[symbol] = {
            "total": [round(float(v), 4) for v in total / total.iloc[0] * 100],
            "price": [round(float(v), 4) for v in price / price.iloc[0] * 100],
            "yield": round(paid, 5), "growth": None if growth is None else round(growth, 4),
        }
    return assets


def _refresh() -> None:
    global _retry_at
    try:
        cache.put(KEY, download(list(ASSETS), last_month()), 40 * cache.DAY)
    except Exception as error:
        _retry_at = time.time() + cache.HOUR
        LOG.warning("Portfolio data was not refreshed: %s", error)
    finally:
        _refreshing.release()


def data() -> dict[str, Any]:
    """The stored months at once. If a month was completed since, it loads in the background."""
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    entry = cache._read(KEY)
    if entry and entry[1]["month"] > stored["month"] and set(ASSETS) <= set(entry[1]["assets"]):
        stored = entry[1]
    if stored["month"] < last_month() and time.time() > _retry_at and _refreshing.acquire(blocking=False):
        threading.Thread(target=_refresh, daemon=True).start()
    return stored


# --- calculations -----------------------------------------------------------

def correlation(returns: np.ndarray) -> list[list[float | None]]:
    """Pearson correlation between the columns. None if a column never moves."""
    with np.errstate(all="ignore"):
        matrix = np.atleast_2d(np.corrcoef(returns, rowvar=False))
    return [[round(float(v), 3) if math.isfinite(v) else None for v in row] for row in matrix]


def average_pair(matrix: list[list[float | None]]) -> float | None:
    pairs = [v for i, row in enumerate(matrix) for v in row[i + 1:] if v is not None]
    return sum(pairs) / len(pairs) if pairs else None


def grow(weights: np.ndarray, returns: np.ndarray) -> np.ndarray:
    """Value of 1 invested, set back to the chosen weights every twelve months."""
    parts, values = weights.copy(), [1.0]
    for month, row in enumerate(returns):
        if month and month % 12 == 0:
            parts = weights * parts.sum()
        parts = parts * (1 + row)
        values.append(float(parts.sum()))
    return np.array(values)


def describe(levels: np.ndarray, per_year: int = 12, cash: np.ndarray | None = None) -> dict[str, Any]:
    moves = levels[1:] / levels[:-1] - 1
    volatility = float(moves.std(ddof=1)) * math.sqrt(per_year)
    year = levels[per_year:] / levels[:-per_year] - 1 if len(levels) > per_year else None
    result = {
        "cagr": float(levels[-1] / levels[0]) ** (per_year / len(moves)) - 1,
        "volatility": volatility,
        "worst_fall": float((levels / np.maximum.accumulate(levels) - 1).min()),
        "worst_year": float(year.min()) if year is not None else None,
    }
    if cash is not None:
        result["sharpe"] = float((moves - cash).mean()) * per_year / volatility if volatility else None
    return result


def _levels(asset: dict[str, Any], count: int, field: str = "total") -> np.ndarray:
    return np.array(asset[field][-count:], dtype=float)


def evaluate(portfolio: dict[str, Any], stored: dict[str, Any]) -> dict[str, Any]:
    assets, symbols = stored["assets"], list(portfolio["weights"])
    weights = np.array(list(portfolio["weights"].values()), dtype=float) / 100
    count = min(len(assets[s]["total"]) for s in [*symbols, BENCHMARK, CASH])  # the youngest fund decides
    total = np.column_stack([_levels(assets[s], count) for s in symbols])
    price = np.column_stack([_levels(assets[s], count, "price") for s in symbols])
    returns = total[1:] / total[:-1] - 1
    cash, market = _levels(assets[CASH], count), _levels(assets[BENCHMARK], count)
    cash_returns = cash[1:] / cash[:-1] - 1
    value = grow(weights, returns)
    stats = describe(value, cash=cash_returns)
    matrix = correlation(returns)
    alone = float(weights @ returns.std(axis=0, ddof=1)) * math.sqrt(12)
    yields = np.array([assets[s]["yield"] for s in symbols])
    paid = float(weights @ yields)
    # growth of the income, for dividends only (interest just follows the interest rate): each holding counts by how much of the income it pays
    payers = [i for i, y in enumerate(yields) if y > 0]
    grown = [i for i in payers if assets[symbols[i]]["growth"] is not None]  # a new payer has no five years yet
    base = float(sum(weights[i] * yields[i] for i in grown))
    known = paid > 0 and all(symbols[i] in STOCK_INCOME for i in payers) and base > 0.9 * paid
    spent = grow(weights, price[1:] / price[:-1] - 1)
    months = pd.period_range(end=stored["month"], periods=count, freq="M")
    return {
        **{k: portfolio[k] for k in ("id", "group", "name", "idea", "watch")},
        "kind": "stocks" if set(symbols) <= set(STOCKS) else "funds",
        "from": str(months[0]), "to": str(months[-1]), "years": round((count - 1) / 12, 1),
        "stats": {
            **stats, "yield": paid, "average_correlation": average_pair(matrix),
            "with_market": correlation(np.column_stack([value[1:] / value[:-1], market[1:] / market[:-1]]))[0][1],
            "risk_removed": 1 - stats["volatility"] / alone if alone else None,
            "income_growth": sum(weights[i] * yields[i] * assets[symbols[i]]["growth"] for i in grown) / base if known else None,
            "cagr_income_spent": float(spent[-1]) ** (12 / (count - 1)) - 1,
        },
        "market": describe(market, cash=cash_returns),
        "holdings": [
            {"symbol": s, "name": ASSETS[s][0], "what": ASSETS[s][1], "weight": portfolio["weights"][s] / 100, "stock": s in STOCKS,
             "yield": assets[s]["yield"], **{k: v for k, v in describe(total[:, i]).items() if k in ("cagr", "volatility", "worst_fall")}}
            for i, s in enumerate(symbols)
        ],
        "correlation": matrix,
        "growth": [{"month": str(m), "portfolio": round(float(v) * 100, 1), "market": round(float(b / market[0]) * 100, 1)} for m, v, b in zip(months, value, market)],
    }


def report() -> dict[str, Any]:
    stored = data()
    if stored["month"] not in _reports:
        _reports.clear()
        _reports[stored["month"]] = {"month": stored["month"], "groups": GROUPS, "portfolios": [evaluate(p, stored) for p in PORTFOLIOS]}
    return _reports[stored["month"]]


def compare(symbols: list[str], basis: str, years: int, window: int) -> dict[str, Any]:
    """Correlation of any number of symbols. Unknown ones are skipped and listed in `missing`.

    `rolling` is for the first pair only: the page asks for another pair by sending just those two.
    `window` is its length in months.
    """
    with ThreadPoolExecutor(6) as pool:
        histories = list(pool.map(_history, symbols))
    missing = [s for s, h in zip(symbols, histories) if h is None]
    if len(symbols) - len(missing) < 2:
        raise sources.NotFound(", ".join(missing))
    symbols = [s for s in symbols if s not in missing]
    histories = [h for h in histories if h is not None]
    per_year = YEARLY[basis]
    if basis == "monthly":
        histories = [month_ends(h, last_month()) for h in histories]
    # only dates on which all of them have a price
    levels = pd.concat(histories, axis=1, join="inner", keys=symbols).iloc[-years * per_year - 1:]
    if len(levels) < per_year + 1:
        youngest = max(zip(symbols, histories), key=lambda pair: pair[1].index[0])[0]
        raise ValueError(f"These symbols share less than one year of prices. {youngest} has the shortest history, so try without it.")
    values = levels.to_numpy(dtype=float)
    returns = pd.DataFrame(values[1:] / values[:-1] - 1, columns=symbols)
    dates = [str(d)[:10] for d in levels.index]
    span = window * per_year // 12
    matrix = correlation(returns.to_numpy())
    step = max(1, len(returns) // 250)
    line = returns[symbols[0]].rolling(span).corr(returns[symbols[1]])
    points = [{"date": dates[k + 1], "value": round(float(line[k]), 3)} for k in range(len(line) - 1, -1, -step) if math.isfinite(line[k])]
    return {
        "symbols": symbols, "basis": basis, "from": dates[0], "to": dates[-1], "count": len(returns), "window": window,
        "correlation": matrix, "average": average_pair(matrix), "missing": missing,
        "rolling": {"a": symbols[0], "b": symbols[1], "points": points[::-1]},
        "assets": [{"symbol": s, **{k: v for k, v in describe(values[:, i], per_year).items() if k in ("cagr", "volatility", "worst_fall")}} for i, s in enumerate(symbols)],
    }


def _history(symbol: str) -> pd.Series | None:
    try:
        raw = sources.yahoo_history(symbol)
    except Exception as error:
        LOG.warning("No prices for %s: %s", symbol, error)
        return None
    series = pd.Series(raw["adjusted"], index=pd.to_datetime(raw["dates"]), dtype=float)
    return series[series > 0]


if __name__ == "__main__":
    SNAPSHOT.write_text(json.dumps(download(list(ASSETS), last_month()), separators=(",", ":")), encoding="utf-8")
    print(f"Saved {len(ASSETS)} assets up to {last_month()}")
