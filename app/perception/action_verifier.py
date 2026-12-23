"""Verify screen changes after an executed action."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import numpy as np

from app.perception.screen_capture import screen_frames
from app.perception.change_detector import FrameChangeDetector


@dataclass(frozen=True)
class VerificationResult:
    changed: bool
    change_score: float
    elapsed_ms: float
    message: str


async def capture_one_frame() -> np.ndarray:
    """Capture one current screen frame."""
    async for frame, _ in screen_frames(fps=1.0):
        return frame

    raise RuntimeError("Could not capture screen.")


async def verify_screen_change(
    before: np.ndarray,
    timeout_seconds: float = 5.0,
    fps: float = 2.0,
    threshold: float = 3.0,
) -> VerificationResult:
    """Check whether the screen changes beyond the configured threshold."""
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")

    started = time.perf_counter()
    detector = FrameChangeDetector(threshold=threshold)
    detector.compare(before)

    last_score = [0.0]

    async def watch():
        async for frame, _ in screen_frames(fps=fps):
            changed, score = detector.compare(frame)
            last_score[0] = score

            if changed:
                return True, score

        return False, last_score[0]

    try:
        changed, score = await asyncio.wait_for(
            watch(),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError:
        changed = False
        score = last_score[0]

    elapsed_ms = (time.perf_counter() - started) * 1000

    return VerificationResult(
        changed=changed,
        change_score=score,
        elapsed_ms=elapsed_ms,
        message=(
            "Significant screen change detected."
            if changed
            else "No significant screen change detected."
        ),
    )
