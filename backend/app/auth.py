"""Login with the accounts of Nalpha. This app only reads its `users` table and never changes that database."""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from collections import defaultdict, deque

import bcrypt
import jwt
import psycopg
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ALGORITHM = "HS256"
TOKEN_SECONDS = 12 * 3600
RECHECK_SECONDS = 300  # how long a verified account is trusted before the database is asked again
MAX_FAILURES, WINDOW_SECONDS = 5, 900
MAX_FAILURES_ANY_ADDRESS = 50  # many addresses can try one account, so the account has its own limit
_DUMMY_HASH = bcrypt.hashpw(b"unused", bcrypt.gensalt()).decode()
_failures: dict[str, deque[float]] = defaultdict(deque)
_verified: dict[int, float] = {}
_lock = threading.Lock()
_bearer = HTTPBearer(auto_error=False)


class Unavailable(Exception):
    """The account database is not configured or does not answer."""


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise Unavailable("DATABASE_URL is not set")
    return url


def _key() -> bytes:
    """Signing key for this app only. A Nalpha token does not work here, and changing the database password logs everyone out."""
    return hmac.new(_database_url().encode(), b"analystick login token", hashlib.sha256).digest()


def _one(query: str, value: str | int) -> tuple | None:
    try:
        with psycopg.connect(_database_url(), connect_timeout=15) as connection:
            connection.read_only = True
            return connection.execute(query, (value,)).fetchone()
    except psycopg.Error as error:
        raise Unavailable(type(error).__name__) from None  # the full message can contain the address


def find_user(username: str) -> tuple[int, str] | None:
    return _one("SELECT id, password_hash FROM users WHERE username = %s", username)


def user_exists(user_id: int) -> bool:
    return _one("SELECT id FROM users WHERE id = %s", user_id) is not None


def login(visitor: str, username: str, password: str) -> str:
    username, now = username.strip().lower(), time.monotonic()
    with _lock:
        for name in [n for n, times in _failures.items() if not times or now - times[-1] > WINDOW_SECONDS]:
            del _failures[name]
        for name, limit in ((f"{visitor}|{username}", MAX_FAILURES), (username, MAX_FAILURES_ANY_ADDRESS)):
            if sum(now - t <= WINDOW_SECONDS for t in _failures.get(name, ())) >= limit:
                raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
    user = find_user(username)
    # Always check a hash, so that timing does not reveal which accounts exist.
    valid = bcrypt.checkpw(password.encode()[:72], (user[1] if user else _DUMMY_HASH).encode())
    with _lock:
        if not user or not valid:
            _failures[f"{visitor}|{username}"].append(now)
            _failures[username].append(now)
            raise HTTPException(401, "Wrong email or password.")
        _failures.pop(f"{visitor}|{username}", None)
        _failures.pop(username, None)
    _verified[user[0]] = now
    return jwt.encode({"sub": str(user[0]), "exp": int(time.time()) + TOKEN_SECONDS}, _key(), ALGORITHM)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> int:
    denied = HTTPException(401, "Please log in.")
    if credentials is None:
        raise denied
    try:
        claims = jwt.decode(credentials.credentials, _key(), [ALGORITHM], options={"require": ["exp", "sub"]})
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise denied from None
    if time.monotonic() - _verified.get(user_id, float("-inf")) > RECHECK_SECONDS:
        if not user_exists(user_id):
            _verified.pop(user_id, None)
            raise denied
        _verified[user_id] = time.monotonic()
    return user_id
