"""Measure real macOS screen capture, change detection, and publication."""
from __future__ import annotations

import argparse
import asyncio
import time

import numpy as np

from app.core.latest_frame import LatestFrame
from app.perception.change_detector import FrameChangeDetector
from app.perception.screen_capture import screen_frames


def percentile(values: list[float], p: float) -> float:
    return float(np.percentile(values, p)) if values else 0.0


async def run_benchmark(duration: float, fps: float, threshold: float) -> None:
    mailbox = LatestFrame()
    detector = FrameChangeDetector(threshold=threshold)

    captured = 0
    changed = 0
    capture_timestamps: list[float] = []
    detection_times: list[float] = []
    publication_times: list[float] = []

    started = time.perf_counter()
    deadline = started + duration

    print(f"\nRunning real-screen benchmark: {duration:.1f}s at target {fps:.1f} FPS")
    print("Keep your screen active. You can move a window or scroll during the test.")
    print("")

    async for frame, captured_at in screen_frames(fps=fps):
        if time.perf_counter() >= deadline:
            break

        captured += 1
        capture_timestamps.append(captured_at)

        detection_started = time.perf_counter()
        is_changed, score = detector.compare(frame)
        detection_times.append(
            (time.perf_counter() - detection_started) * 1000
        )

        if is_changed:
            publish_started = time.perf_counter()
            await mailbox.publish(frame, captured_at)
            publication_times.append(
                (time.perf_counter() - publish_started) * 1000
            )
            changed += 1

    elapsed = time.perf_counter() - started
    intervals_ms = [
        (capture_timestamps[i] - capture_timestamps[i - 1]) * 1000
        for i in range(1, len(capture_timestamps))
    ]

    print("=" * 55)
    print("REAL SCREEN PIPELINE RESULTS")
    print("=" * 55)
    print(f"Duration:                    {elapsed:.2f} seconds")
    print(f"Target capture FPS:          {fps:.2f}")
    print(f"Actual capture FPS:          {captured / elapsed:.2f}")
    print(f"Frames captured:             {captured}")
    print(f"Changed frames published:    {changed}")
    print(f"Unchanged frames filtered:   {captured - changed}")

    print("\nCapture interval:")
    print(f"  Median:                    {percentile(intervals_ms, 50):.2f} ms")
    print(f"  P95:                       {percentile(intervals_ms, 95):.2f} ms")

    print("\nChange detection processing:")
    print(f"  Median:                    {percentile(detection_times, 50):.3f} ms")
    print(f"  P95:                       {percentile(detection_times, 95):.3f} ms")

    print("\nMailbox publication:")
    print(f"  Median:                    {percentile(publication_times, 50):.3f} ms")
    print(f"  P95:                       {percentile(publication_times, 95):.3f} ms")

    latest = await mailbox.get()
    print(f"\nLatest mailbox version:      {latest.version if latest else 0}")
    print("=" * 55)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=15.0)
    parser.add_argument("--fps", type=float, default=5.0)
    parser.add_argument("--threshold", type=float, default=3.0)
    args = parser.parse_args()

    if args.duration <= 0 or args.fps <= 0:
        parser.error("duration and fps must be greater than zero")

    asyncio.run(run_benchmark(args.duration, args.fps, args.threshold))


if __name__ == "__main__":
    main()
