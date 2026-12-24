"""Profile BGRA capture using the same loop as the RGB baseline."""
from __future__ import annotations

import argparse
import asyncio
import time

import cv2
import mss
import numpy as np

from app.core.latest_frame import LatestFrame
from app.perception.change_detector import FrameChangeDetector


def report(name: str, values: list[float]) -> None:
    if not values:
        print(f"{name}: no samples")
        return

    print(
        f"{name:<30} "
        f"P50: {np.percentile(values, 50):8.3f} ms | "
        f"P95: {np.percentile(values, 95):8.3f} ms | "
        f"Max: {max(values):8.3f} ms"
    )


async def run(duration: float, target_fps: float) -> None:
    interval = 1.0 / target_fps
    mailbox = LatestFrame()
    detector = FrameChangeDetector(threshold=3.0)

    grab_times = []
    acquisition_times = []
    detection_times = []
    conversion_times = []
    publication_times = []
    frame_intervals = []

    captured = 0
    changed = 0
    previous_capture = None

    print(f"\nBGRA capture-stage profiling: {duration}s at {target_fps} FPS")
    print("Move windows or scroll during the test.\n")

    started = time.perf_counter()
    deadline = started + duration

    with mss.MSS() as capture:
        monitors = capture.monitors
        if len(monitors) <= 1:
            raise RuntimeError("No primary monitor detected")

        monitor = monitors[1]

        while time.perf_counter() < deadline:
            loop_started = time.perf_counter()

            stage_started = time.perf_counter()
            shot = capture.grab(monitor)
            grab_times.append((time.perf_counter() - stage_started) * 1000)

            stage_started = time.perf_counter()
            bgra = np.asarray(shot)
            captured_at = time.perf_counter()
            acquisition_times.append(
                (captured_at - stage_started) * 1000
            )

            if previous_capture is not None:
                frame_intervals.append(
                    (captured_at - previous_capture) * 1000
                )
            previous_capture = captured_at

            stage_started = time.perf_counter()
            is_changed, _ = detector.compare(bgra)
            detection_times.append(
                (time.perf_counter() - stage_started) * 1000
            )

            if is_changed:
                stage_started = time.perf_counter()
                rgb = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGB)
                conversion_times.append(
                    (time.perf_counter() - stage_started) * 1000
                )

                stage_started = time.perf_counter()
                await mailbox.publish(rgb, captured_at)
                publication_times.append(
                    (time.perf_counter() - stage_started) * 1000
                )
                changed += 1

            captured += 1

            remaining = interval - (time.perf_counter() - loop_started)
            if remaining > 0:
                await asyncio.sleep(remaining)

    elapsed = time.perf_counter() - started

    print("=" * 76)
    print("BGRA REAL SCREEN CAPTURE STAGE PROFILE")
    print("=" * 76)
    print(f"Elapsed time:                    {elapsed:.2f} seconds")
    print(f"Target FPS:                      {target_fps:.2f}")
    print(f"Actual FPS:                      {captured / elapsed:.2f}")
    print(f"Frames captured:                 {captured}")
    print(f"Changed frames published:        {changed}")
    print(f"Unchanged frames filtered:       {captured - changed}")
    print()
    report("mss.grab()", grab_times)
    report("BGRA array acquisition", acquisition_times)
    report("Change detection (BGRA)", detection_times)
    report("BGRA-to-RGB (changed only)", conversion_times)
    report("Mailbox publication", publication_times)
    report("Frame-to-frame interval", frame_intervals)
    print("=" * 76)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=20)
    parser.add_argument("--fps", type=float, default=20)
    args = parser.parse_args()

    if args.duration <= 0 or args.fps <= 0:
        parser.error("duration and fps must be greater than zero")

    asyncio.run(run(args.duration, args.fps))


if __name__ == "__main__":
    main()
