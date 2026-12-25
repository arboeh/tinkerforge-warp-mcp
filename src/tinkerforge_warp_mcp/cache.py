# Copyright (C) 2026 arboeh
# SPDX-License-Identifier: AGPL-3.0-only

"""In-memory cache of the latest payload per topic."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CacheEntry:
    """Latest payload of one topic; immutable, so callers always hold a copy."""

    payload: bytes
    received_at: float


class StateCache:
    """Thread-safe store keyed by topic suffix (relative to the base topic)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: dict[str, CacheEntry] = {}

    def set(self, topic: str, payload: bytes) -> None:
        entry = CacheEntry(payload=bytes(payload), received_at=self._clock())
        with self._lock:
            self._entries[topic] = entry

    def discard(self, topic: str) -> None:
        """Drop the value of ``topic`` so it is not served as current any longer."""
        with self._lock:
            self._entries.pop(topic, None)

    def get(self, topic: str) -> CacheEntry | None:
        with self._lock:
            return self._entries.get(topic)

    def age_s(self, entry: CacheEntry) -> float:
        """Seconds since ``entry`` was received."""
        return max(0.0, self._clock() - entry.received_at)

    def topics(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._entries))

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
