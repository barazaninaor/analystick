import pytest
from fastapi.testclient import TestClient

from app import analysis, auth, main, sources

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def logged_in():
    main._hits.clear()
    main.app.dependency_overrides[auth.current_user] = lambda: 1
    yield
    main.app.dependency_overrides.clear()


def failing(error):
    def call(symbol):
        raise error
    return call


@pytest.mark.parametrize("error,status", [(sources.NotFound("X"), 404), (analysis.Unsupported("fund"), 422), (RuntimeError("secret detail"), 502)])
def test_errors_are_clear_and_do_not_leak(monkeypatch, error, status):
    monkeypatch.setattr(analysis, "analyze", failing(error))
    response = client.get("/api/analyze/XYZ")
    assert response.status_code == status and "secret" not in response.text


def test_symbol_validation_and_share_class(monkeypatch):
    seen = []
    monkeypatch.setattr(analysis, "analyze", lambda s: seen.append(s) or {"symbol": s})
    assert client.get("/api/analyze/brk.b").json() == {"symbol": "BRK-B"}
    assert client.get("/api/analyze/teva.ta").json() == {"symbol": "TEVA.TA"}
    assert client.get("/api/analyze/A B;C").status_code == 400
    assert len(seen) == 2


def test_dcf_rejects_unknown_and_out_of_range(monkeypatch):
    monkeypatch.setattr(analysis, "analyze", lambda s: {"dcf": {"assumptions": {"wacc": 0.1, "wacc_mature": 0.1}}, "quote": {"price": 1}})
    assert client.post("/api/dcf/AAPL", json={"shares": 5}).status_code == 422
    assert client.post("/api/dcf/AAPL", json={"wacc": 5}).status_code == 422


def test_rate_limit():
    codes = [client.get("/api/search").status_code for _ in range(main.REQUESTS_PER_MINUTE + 1)]
    assert codes[-2:] == [200, 429]


def test_unknown_api_path():
    assert client.get("/api/nope").status_code == 404


def test_the_published_site_may_call_the_api():
    """GitHub Pages is another address, so the server must name it. Read at import, hence the fresh process."""
    import os
    import subprocess
    import sys

    code = (
        "from fastapi.testclient import TestClient; from app.main import app; c = TestClient(app);"
        "print([c.get('/api/health', headers={'Origin': o}).headers.get('access-control-allow-origin')"
        " for o in ('https://site.example', 'https://other.example')])"
    )
    env = {**os.environ, "ALLOWED_ORIGINS": "https://site.example"}
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "['https://site.example', None]"


LISTING = {"currency": "ILA", "longName": "Teva Pharmaceutical", "shortName": "TEVA", "instrumentType": "EQUITY", "regularMarketPrice": 13430.0}
HOME = {"sector": "Healthcare", "industry": "Drugs", "country": "Israel", "beta": 0.7, "shortName": "Teva", "marketCap": 100.0}


def test_backup_uses_the_currency_of_the_filings(monkeypatch):
    monkeypatch.setattr(sources, "finviz_as_info", lambda s: {**HOME, "financialCurrency": "USD"})
    assert analysis.backup_info("TSM", {"currency": "TWD"}, RuntimeError())["financialCurrency"] == "TWD"
    with pytest.raises(analysis.Unsupported):  # foreign company, unknown currency
        analysis.backup_info("XYZ", None, RuntimeError())


def test_backup_for_a_share_listed_abroad(monkeypatch):
    monkeypatch.setattr(sources, "finviz_as_info", lambda s: dict(HOME))
    monkeypatch.setattr(sources, "yahoo_listing", lambda s: dict(LISTING))
    monkeypatch.setattr(sources, "fx_rate", lambda a, b: {("USD", "ILS"): 3.3}[a, b])
    info = analysis.backup_info("TEVA.TA", {"currency": "USD"}, sources.NotFound("TEVA.TA"))
    assert info["marketCap"] == pytest.approx(330) and info["currency"] == "ILA" and info["financialCurrency"] == "USD"
    with pytest.raises(analysis.Unsupported):  # exists, but no second source: not "not found"
        analysis.backup_info("LUMI.TA", None, sources.NotFound("LUMI.TA"))


def test_a_symbol_that_does_not_exist_is_still_not_found(monkeypatch):
    monkeypatch.setattr(sources, "yahoo_listing", failing(sources.NotFound("QQQQ.TA")))
    with pytest.raises(sources.NotFound):
        analysis.backup_info("QQQQ.TA", None, sources.NotFound("QQQQ.TA"))


def test_portfolios_and_correlations(monkeypatch):
    assert len(client.get("/api/portfolios").json()["portfolios"]) >= 30
    seen = []
    monkeypatch.setattr(main.portfolios, "compare", lambda *a: seen.append(a) or {})
    assert client.get("/api/correlations?symbols=spy; gld SPY,&years=5").status_code == 200
    assert seen == [(["SPY", "GLD"], "monthly", 5, 36)]
    assert client.get("/api/correlations?symbols=SPY").status_code == 400
    assert client.get("/api/correlations?symbols=" + ",".join(f"S{i}" for i in range(120))).status_code == 200
    assert len(seen[-1][0]) == 120
    assert client.get("/api/correlations?symbols=A,B&years=7").status_code == 422
    main.app.dependency_overrides.clear()
    assert client.get("/api/portfolios").status_code in (401, 503)
