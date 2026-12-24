"""HTTP API, and the built React app when it exists next to it."""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import analysis, auth, portfolios, sources

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
LOG = logging.getLogger(__name__)
DIST = Path(os.environ.get("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
REQUESTS_PER_MINUTE = 60

app = FastAPI(title="Analystick", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)

_hits: dict[str, deque[float]] = defaultdict(deque)
_hits_lock = threading.Lock()


def visitor_address(request: Request) -> str:
    # The hosting proxy appends the address it saw, so only the last entry is trustworthy.
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return forwarded or (request.client.host if request.client else "unknown")


@app.middleware("http")
async def limit_requests(request: Request, call_next):  # type: ignore[no-untyped-def]
    """A simple per-visitor limit, so one caller cannot get the server blocked by Yahoo."""
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        visitor = visitor_address(request)
        now = time.monotonic()
        with _hits_lock:
            if len(_hits) > 5000:
                _hits.clear()
            hits = _hits[visitor]
            while hits and hits[0] < now - 60:
                hits.popleft()
            blocked = len(hits) >= REQUESTS_PER_MINUTE
            if not blocked:
                hits.append(now)
        if blocked:
            return JSONResponse({"detail": "Too many requests. Wait a minute and try again."}, 429)
    return await call_next(request)


# Added last so that it wraps everything, including the "too many requests" answer.
ALLOWED_ORIGINS = [origin for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",") if origin]
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])


def parse_symbol(raw: str) -> str:
    symbol = raw.strip().upper()
    if not sources.SYMBOL.fullmatch(symbol):
        raise HTTPException(400, "A symbol has letters, digits, dots and dashes only, for example AAPL or TEVA.TA.")
    # Yahoo writes US share classes with a dash: BRK.B -> BRK-B
    head, _, tail = symbol.partition(".")
    return f"{head}-{tail}" if tail in {"A", "B"} else symbol


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


@app.exception_handler(auth.Unavailable)
def login_unavailable(request: Request, error: auth.Unavailable) -> JSONResponse:
    LOG.error("Login is unavailable: %s", error)
    return JSONResponse({"detail": "Login is not available right now. Try again in a minute."}, 503)


@app.post("/api/login")
def login(body: Credentials, request: Request) -> dict[str, str]:
    return {"token": auth.login(visitor_address(request), body.username, body.password)}


@app.get("/api/search")
def search(q: str = "") -> list[dict]:
    query = q.strip()[:40]
    if not query:
        return []
    try:
        return sources.yahoo_search(query)
    except Exception as error:
        LOG.warning("Search failed: %s", error)
        return []


@app.get("/api/analyze/{symbol}", dependencies=[Depends(auth.current_user)])
def analyze(symbol: str) -> dict:
    name = parse_symbol(symbol)
    try:
        return analysis.analyze(name)
    except sources.NotFound:
        raise HTTPException(404, f"No stock was found for {name}. Check the spelling, or search by company name.") from None
    except analysis.Unsupported as error:
        raise HTTPException(422, str(error)) from None
    except Exception:
        LOG.exception("Analysis of %s failed", name)
        raise HTTPException(502, "The data sources did not answer. Try again in a minute.") from None


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    growth_1: float | None = None
    growth_2: float | None = None
    growth_limit: float | None = None
    terminal_growth: float | None = None
    margin_target: float | None = None
    wacc: float | None = None
    ronic: float | None = None
    sales_to_capital: float | None = None
    tax_target: float | None = None


@app.post("/api/dcf/{symbol}", dependencies=[Depends(auth.current_user)])
def dcf(symbol: str, changes: Changes) -> dict:
    name = parse_symbol(symbol)
    analyze(name)  # reports a bad symbol the same way as the main page
    try:
        return analysis.custom_dcf(name, changes.model_dump(exclude_none=True))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.get("/api/portfolios", dependencies=[Depends(auth.current_user)])
def model_portfolios() -> dict:
    return portfolios.report()


@app.get("/api/correlations", dependencies=[Depends(auth.current_user)])
def correlations(symbols: str, basis: Literal["monthly", "daily"] = "monthly", years: Literal["3", "5", "10"] = "10", window: Literal["12", "24", "36"] = "36") -> dict:
    names = list(dict.fromkeys(parse_symbol(s) for s in symbols.replace(",", " ").split()[:50]))
    if not 2 <= len(names) <= portfolios.MAX_SYMBOLS:
        raise HTTPException(400, f"Enter 2 to {portfolios.MAX_SYMBOLS} different symbols.")
    try:
        return portfolios.compare(names, basis, int(years), int(window))
    except sources.NotFound as error:
        raise HTTPException(404, f"No price history was found for {error}.") from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.api_route("/api/{path:path}", methods=["GET", "POST"], include_in_schema=False)
def unknown_api(path: str) -> None:
    raise HTTPException(404, "Unknown API address.")


if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        file = (DIST / path).resolve()
        if path and file.is_file() and file.is_relative_to(DIST.resolve()):
            return FileResponse(file)
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
