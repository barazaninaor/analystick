"""Number helpers. Missing data is always None, never a guess or a zero."""

from __future__ import annotations

import math
from statistics import median
from typing import Any, Iterable, Sequence

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130 Safari/537.36"
    )
}
SEC_HEADERS = {"User-Agent": "Analystick personal research tool admin@example.com"}
_SUFFIX = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}


def num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def parse_number(text: Any) -> float | None:
    """'12.5%' -> 0.125, '5.2B' -> 5.2e9, '$1,200' -> 1200, '-' -> None."""
    if text is None:
        return None
    raw = str(text).strip().replace(",", "").replace("$", "").replace(" ", "")
    if not raw or raw in {"-", "NA", "N/A"}:
        return None
    scale = 1.0
    if raw.endswith("%"):
        raw, scale = raw[:-1], 0.01
    elif raw[-1].upper() in _SUFFIX and len(raw) > 1:
        raw, scale = raw[:-1], _SUFFIX[raw[-1].upper()]
    value = num(raw)
    return None if value is None else value * scale


def div(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def add(*values: float | None) -> float | None:
    """Sum the known values; None only if every value is missing."""
    known = [v for v in values if v is not None]
    return sum(known) if known else None


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def known(values: Iterable[float | None]) -> list[float]:
    return [v for v in values if v is not None]


def med(values: Iterable[float | None]) -> float | None:
    items = known(values)
    return median(items) if items else None


def mean(values: Iterable[float | None]) -> float | None:
    items = known(values)
    return sum(items) / len(items) if items else None


def cagr(series: Sequence[float | None], years: int) -> float | None:
    """Compound growth over `years` periods, ending at the last value."""
    if years < 1 or len(series) <= years:
        return None
    start, end = series[-1 - years], series[-1]
    if start is None or end is None or start <= 0 or end <= 0:
        return None
    return (end / start) ** (1 / years) - 1


def clean(value: Any) -> Any:
    """Make a structure JSON safe: NaN and infinity become null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if hasattr(value, "item"):
        return clean(value.item())
    return value
