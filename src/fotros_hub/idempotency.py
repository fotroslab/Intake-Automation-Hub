"""Idempotency key store.

In-memory store keyed by the caller-supplied idempotency key. A replay with the
same key returns the cached run instead of reprocessing. Sufficient for the
bounded MVP; production would use Redis or a durable table.
"""

from __future__ import annotations

from typing import Optional

from .models import Run


class IdempotencyStore:
    def __init__(self) -> None:
        self._cache: dict[str, Run] = {}

    def get(self, key: str) -> Optional[Run]:
        return self._cache.get(key)

    def set(self, key: str, run: Run) -> None:
        self._cache[key] = run

    def contains(self, key: str) -> bool:
        return key in self._cache

    def keys(self) -> list[str]:
        return list(self._cache.keys())
