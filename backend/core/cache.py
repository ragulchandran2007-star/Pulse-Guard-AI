"""Lightweight thread-safe in-memory TTL cache for fast read-heavy endpoints.

Avoids repeated round-trips to remote PostgreSQL (e.g., Render Oregon) on every tab click.
Write endpoints invalidate relevant cache keys immediately so data stays fresh.
"""

import time
from threading import Lock
from typing import Any


class TTLCache:
    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = Lock()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: float = 10.0) -> None:
        with self._lock:
            self._store[key] = (time.monotonic() + ttl_seconds, value)

    def invalidate(self, prefix: str = "") -> None:
        with self._lock:
            if not prefix:
                self._store.clear()
                return
            for k in list(self._store.keys()):
                if k.startswith(prefix):
                    del self._store[k]


api_cache = TTLCache()
