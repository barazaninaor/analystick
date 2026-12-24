import pytest
from fastapi.testclient import TestClient

from app import analysis, main, sources

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def fresh_limit():
    main._hits.clear()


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
