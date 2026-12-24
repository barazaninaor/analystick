import bcrypt
import jwt
import pytest
from fastapi.testclient import TestClient

from app import analysis, auth, main

client = TestClient(main.app)
HASH = bcrypt.hashpw(b"correct horse", bcrypt.gensalt(4)).decode()


@pytest.fixture(autouse=True)
def accounts(monkeypatch):
    main._hits.clear()
    auth._failures.clear()
    auth._verified.clear()
    monkeypatch.setenv("DATABASE_URL", "postgresql://test")
    monkeypatch.setattr(auth, "find_user", lambda name: (7, HASH) if name == "me@example.com" else None)
    monkeypatch.setattr(auth, "user_exists", lambda user_id: user_id == 7)
    monkeypatch.setattr(analysis, "analyze", lambda symbol: {"symbol": symbol})


def log_in(password="correct horse", username=" Me@Example.com"):
    return client.post("/api/login", json={"username": username, "password": password})


def analyze(token):
    return client.get("/api/analyze/AAPL", headers={"Authorization": f"Bearer {token}"}).status_code


def test_login_opens_the_analysis():
    assert client.get("/api/analyze/AAPL").status_code == 401
    assert client.post("/api/dcf/AAPL", json={}).status_code == 401
    assert analyze(log_in().json()["token"]) == 200


def test_wrong_password_and_unknown_account_look_the_same():
    wrong, unknown = log_in("wrong"), log_in(username="other@example.com")
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()


def test_five_failures_lock_even_the_right_password():
    for _ in range(5):
        assert log_in("wrong").status_code == 401
    assert log_in().status_code == 429


@pytest.mark.parametrize("claims,key", [
    ({"sub": "7", "exp": 1}, None), ({"sub": "8", "exp": 4e9}, None), ({"sub": "7"}, None), ({"sub": "7", "exp": 4e9}, b"x" * 32),
])
def test_expired_removed_endless_and_forged_tokens_fail(claims, key):
    assert analyze(jwt.encode(claims, key or auth._key(), "HS256")) == 401


def test_unsigned_token_fails():
    assert analyze(jwt.encode({"sub": "7", "exp": 4e9}, None, "none")) == 401


def test_removed_account_loses_access_after_the_recheck(monkeypatch):
    token = log_in().json()["token"]
    monkeypatch.setattr(auth, "user_exists", lambda user_id: False)
    auth._verified.clear()
    assert analyze(token) == 401


def test_without_a_database_nothing_opens(monkeypatch):
    token = log_in().json()["token"]
    monkeypatch.delenv("DATABASE_URL")
    assert analyze(token) == 503


def test_database_errors_do_not_leak(monkeypatch):
    def down(name):
        raise auth.Unavailable("secret host")
    monkeypatch.setattr(auth, "find_user", down)
    answer = log_in()
    assert answer.status_code == 503 and "secret" not in answer.text
