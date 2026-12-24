"""Low-cost visual change detector for screen frames."""
from __future__ import annotations

import cv2
import numpy as np


class FrameChangeDetector:
    """Compare downscaled grayscale frames.

    Accepts grayscale, RGB, or BGRA input.
    """

    def __init__(self, threshold: float = 3.0, width: int = 320) -> None:
        if threshold < 0:
            raise ValueError("threshold must be non-negative")
        if width < 16:
            raise ValueError("width must be at least 16 pixels")

        self.threshold = float(threshold)
        self.width = int(width)
        self._previous: np.ndarray | None = None

    def _prepare(self, frame: np.ndarray) -> np.ndarray:
        if frame is None or frame.size == 0:
            raise ValueError("frame must be a non-empty image")

        if frame.ndim == 2:
            gray = frame
        elif frame.ndim == 3 and frame.shape[2] == 4:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
        elif frame.ndim == 3 and frame.shape[2] >= 3:
            gray = cv2.cvtColor(frame[:, :, :3], cv2.COLOR_RGB2GRAY)
        else:
            raise ValueError("frame must be grayscale, RGB, or BGRA")

        height, width = gray.shape[:2]
        target_height = max(1, round(height * self.width / width))

        return cv2.resize(
            gray,
            (self.width, target_height),
            interpolation=cv2.INTER_AREA,
        )

    def compare(self, frame: np.ndarray) -> tuple[bool, float]:
        """Return (changed, mean_absolute_difference)."""
        current = self._prepare(frame)

        if self._previous is None or self._previous.shape != current.shape:
            self._previous = current
            return True, 255.0

        difference = cv2.absdiff(current, self._previous)
        score = float(np.mean(difference))
        changed = score >= self.threshold

        if changed:
            self._previous = current

        return changed, score
