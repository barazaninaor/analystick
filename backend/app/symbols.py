"""Writes the list behind the search suggestions: US-listed companies, largest first.

Run `python -m app.symbols` to refresh frontend/public/symbols.json.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

from .sources import SEC_HEADERS

TARGET = Path(__file__).resolve().parents[2] / "frontend" / "public" / "symbols.json"
NOT_A_COMPANY = re.compile(r"\b(ETF|ETN|SPDR|ISHARES|PROSHARES|FUND|FUNDS)\b", re.I)
SPECIAL_SHARE = re.compile(r"-(P[A-Z]?|WT?|WS|U|UN|R|RT)$")  # preferred shares, warrants, units and rights


def tidy(name: str, symbol: str) -> str:
    name = re.sub(r"\s*[/\\][A-Z .]{2,}[/\\]?\s*$", "", name).strip()
    if name != name.upper():
        return name

    def word(match: re.Match[str]) -> str:
        text = match.group()
        if text in {"INC", "CO", "CORP", "LTD", "THE", "NEW"}:
            return text.capitalize()
        if text in {"OF", "AND", "FOR", "DE"}:
            return text.lower()
        return text if text == symbol or len(text) < 3 or not re.search("[AEIOUY]", text) else text.capitalize()

    return re.sub(r"[A-Z]+(?:'[A-Z]+)?", word, name)


def rows(data: list[list]) -> list[list[str]]:
    out = []
    for _, name, symbol, exchange in data:
        if exchange and symbol and name and not NOT_A_COMPANY.search(name) and not SPECIAL_SHARE.search(symbol):
            out.append([symbol, tidy(name, symbol), exchange])
    return out


if __name__ == "__main__":
    response = httpx.get("https://www.sec.gov/files/company_tickers_exchange.json", headers=SEC_HEADERS, timeout=30)
    response.raise_for_status()
    found = rows(response.json()["data"])
    TARGET.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(len(found), "companies written")
