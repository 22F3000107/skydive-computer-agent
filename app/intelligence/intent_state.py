"""Versioned intent state: newer user instructions supersede older work."""
from __future__ import annotations
from dataclasses import dataclass
import asyncio
import time

@dataclass(frozen=True)
class Intent:
    version: int
    text: str
    created_at: float

class IntentState:
    def __init__(self):
        self._version = 0
        self._current: Intent | None = None
        self._condition = asyncio.Condition()

    @property
    def current(self) -> Intent | None:
        return self._current

    async def update(self, text: str) -> Intent:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Intent text cannot be empty")
        async with self._condition:
            self._version += 1
            self._current = Intent(self._version, cleaned, time.perf_counter())
            self._condition.notify_all()
            return self._current

    def is_current(self, version: int) -> bool:
        return self._current is not None and self._current.version == version

    async def wait_for_change(self, after_version: int) -> Intent:
        async with self._condition:
            await self._condition.wait_for(
                lambda: self._current is not None and self._current.version > after_version
            )
            return self._current
