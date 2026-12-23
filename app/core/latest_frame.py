"""A single-slot, latest-frame-wins mailbox for screen frames."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional
import numpy as np


@dataclass(frozen=True)
class FrameSnapshot:
    frame: np.ndarray
    version: int
    captured_at: float


class LatestFrame:
    """Stores only the newest frame; producers never build a frame backlog."""

    def __init__(self) -> None:
        self._condition = asyncio.Condition()
        self._snapshot: Optional[FrameSnapshot] = None
        self._version = 0

    async def publish(self, frame: np.ndarray, captured_at: float) -> FrameSnapshot:
        async with self._condition:
            self._version += 1
            self._snapshot = FrameSnapshot(frame=frame, version=self._version,
                                           captured_at=captured_at)
            self._condition.notify_all()
            return self._snapshot

    async def get(self) -> Optional[FrameSnapshot]:
        async with self._condition:
            return self._snapshot

    async def wait_for_newer(self, after_version: int) -> FrameSnapshot:
        async with self._condition:
            await self._condition.wait_for(
                lambda: self._snapshot is not None and self._snapshot.version > after_version
            )
            assert self._snapshot is not None
            return self._snapshot
