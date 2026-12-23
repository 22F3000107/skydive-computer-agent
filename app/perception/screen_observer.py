"""Screen capture + change detection + latest-frame publication."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from app.core.latest_frame import LatestFrame
from app.perception.change_detector import FrameChangeDetector
from app.perception.screen_capture import screen_frames


@dataclass
class ObserverStats:
    frames_seen: int = 0
    changed_frames: int = 0
    last_change_score: float = 0.0
    capture_started_at: float = 0.0
    last_publish_duration_ms: float = 0.0

    @property
    def elapsed_seconds(self) -> float:
        if not self.capture_started_at:
            return 0.0
        return max(0.0, time.perf_counter() - self.capture_started_at)

    @property
    def observed_fps(self) -> float:
        elapsed = self.elapsed_seconds
        return self.frames_seen / elapsed if elapsed > 0 else 0.0


async def observe_screen(
    mailbox: LatestFrame,
    stats: ObserverStats,
    stop_event: asyncio.Event,
    fps: float = 5.0,
    change_threshold: float = 3.0,
) -> None:
    """Publish only changed frames; keep only the latest published frame."""
    detector = FrameChangeDetector(threshold=change_threshold)
    stats.capture_started_at = time.perf_counter()
    async for frame, captured_at in screen_frames(fps=fps):
        if stop_event.is_set():
            break
        stats.frames_seen += 1
        changed, score = detector.compare(frame)
        stats.last_change_score = score
        if changed:
            started = time.perf_counter()
            await mailbox.publish(frame, captured_at)
            stats.last_publish_duration_ms = (time.perf_counter() - started) * 1000
            stats.changed_frames += 1
        # screen_frames is an async generator; this yield lets other tasks run.
        await asyncio.sleep(0)
