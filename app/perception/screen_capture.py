"""macOS-compatible screen capture using mss."""
from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator

import mss
import numpy as np


async def screen_frames(fps: float = 5.0, monitor_index: int = 1) -> AsyncIterator[tuple[np.ndarray, float]]:
    """Yield RGB frames. Start at 5 FPS; tune after measuring CPU and latency."""
    if fps <= 0:
        raise ValueError("fps must be greater than zero")
    interval = 1.0 / fps
    with mss.MSS() as capture:
        monitors = capture.monitors
        if monitor_index >= len(monitors):
            raise ValueError(
                f"Monitor index {monitor_index} unavailable; detected {len(monitors)-1} monitor(s)"
            )
        monitor = monitors[monitor_index]
        while True:
            started = time.perf_counter()
            shot = capture.grab(monitor)
            frame = np.asarray(shot)[:, :, :3][:, :, ::-1].copy()  # BGRA -> RGB
            yield frame, time.perf_counter()
            elapsed = time.perf_counter() - started
            await asyncio.sleep(max(0.0, interval - elapsed))


async def screen_frames_bgra(
    fps: float = 5.0,
    monitor_index: int = 1,
) -> AsyncIterator[tuple[np.ndarray, float]]:
    """Yield BGRA frames without a full-resolution RGB conversion."""
    if fps <= 0:
        raise ValueError("fps must be greater than zero")

    interval = 1.0 / fps

    with mss.MSS() as capture:
        monitors = capture.monitors

        if monitor_index >= len(monitors):
            raise ValueError(
                f"Monitor index {monitor_index} unavailable; "
                f"detected {len(monitors) - 1} monitor(s)"
            )

        monitor = monitors[monitor_index]

        while True:
            started = time.perf_counter()
            shot = capture.grab(monitor)
            frame = np.asarray(shot)  # BGRA; avoid RGB conversion and copy
            yield frame, time.perf_counter()

            elapsed = time.perf_counter() - started
            await asyncio.sleep(max(0.0, interval - elapsed))
