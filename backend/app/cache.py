"""Small TTL cache: memory first, pickled to disk so a restart does not refetch everything.

There is no database. Everything the app shows can be rebuilt from public sources,
so losing the cache only costs a slower first request.
"""

from __future__ import annotations

import hashlib
import os
import pickle
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

HOUR = 3600
DAY = 24 * HOUR
MAX_MEMORY_ENTRIES = 400

_DIR = Path(os.environ.get("CACHE_DIR", Path(tempfile.gettempdir()) / "analystick-cache"))
_memory: dict[str, tuple[float, Any]] = {}
_guard = threading.Lock()
_key_locks: dict[str, threading.Lock] = {}


def _path(key: str) -> Path:
    return _DIR / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.pkl"


def _read(key: str) -> tuple[float, Any] | None:
    entry = _memory.get(key)
    if entry is not None:
        return entry
    try:
        entry = pickle.loads(_path(key).read_bytes())
    except (OSError, pickle.PickleError, EOFError, AttributeError, ImportError):
        return None
    _remember(key, entry)
    return entry


def _remember(key: str, entry: tuple[float, Any]) -> None:
    with _guard:
        if len(_memory) >= MAX_MEMORY_ENTRIES:
            for old in sorted(_memory, key=lambda k: _memory[k][0])[: MAX_MEMORY_ENTRIES // 4]:
                _memory.pop(old, None)
        _memory[key] = entry


def put(key: str, value: Any, ttl: float) -> None:
    entry = (time.time() + ttl, value)
    _remember(key, entry)
    try:
        _DIR.mkdir(parents=True, exist_ok=True)
        temporary = _path(key).with_suffix(f".{threading.get_ident()}.tmp")
        temporary.write_bytes(pickle.dumps(entry))
        temporary.replace(_path(key))
    except OSError:
        pass  # a read-only disk only means the cache lives in memory


def cached(key: str, ttl: float, load: Callable[[], Any], stale_ok: bool = True) -> Any:
    """Return a fresh value, loading it once even if several requests ask together.

    If loading fails and an expired value exists, the expired value is served.
    """
    entry = _read(key)
    if entry and entry[0] > time.time():
        return entry[1]
    with _guard:
        lock = _key_locks.setdefault(key, threading.Lock())
    with lock:
        entry = _read(key)
        if entry and entry[0] > time.time():
            return entry[1]
        try:
            value = load()
        except Exception:
            if stale_ok and entry:
                return entry[1]
            raise
        put(key, value, ttl)
        return value
