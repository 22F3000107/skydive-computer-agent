"""Compare sequential and concurrent latest-frame pipelines using real macOS capture.

The processing delay is simulated. This measures capture/concurrency behavior,
not LLM inference or end-to-end agent latency.
"""
from __future__ import annotations

import argparse
import asyncio
import statistics
import time

import numpy as np

from app.core.latest_frame import LatestFrame
from app.perception.screen_capture import screen_frames


def percentile(values: list[float], p: float) -> float:
    return float(np.percentile(values, p)) if values else 0.0


def report(name: str, result: dict) -> None:
    print(f"\n--- {name} ---")
    for key, value in result.items():
        if isinstance(value, float):
            print(f"{key}: {value:.2f}")
        else:
            print(f"{key}: {value}")


async def sequential(duration: float, fps: float, delay: float) -> dict:
    captured = processed = 0
    ages: list[float] = []
    started = time.perf_counter()
    deadline = started + duration

    async for frame, captured_at in screen_frames(fps=fps):
        if time.perf_counter() >= deadline:
            break

        captured += 1
        await asyncio.sleep(delay)
        ages.append((time.perf_counter() - captured_at) * 1000)
        processed += 1

    elapsed = time.perf_counter() - started
    return {
        "captured": captured,
        "processed": processed,
        "skipped": 0,
        "capture_fps": captured / elapsed,
        "processing_fps": processed / elapsed,
        "completion_age_p50_ms": percentile(ages, 50),
        "completion_age_p95_ms": percentile(ages, 95),
        "elapsed_seconds": elapsed,
    }


async def concurrent_latest(duration: float, fps: float, delay: float) -> dict:
    mailbox = LatestFrame()
    producer_done = asyncio.Event()
    captured = processed = skipped = 0
    ages: list[float] = []
    started = time.perf_counter()
    deadline = started + duration

    async def producer() -> None:
        nonlocal captured
        async for frame, captured_at in screen_frames(fps=fps):
            if time.perf_counter() >= deadline:
                break
            captured += 1
            await mailbox.publish(frame, captured_at)
        producer_done.set()

    async def consumer() -> None:
        nonlocal processed, skipped
        last_version = 0

        while True:
            if producer_done.is_set():
                latest = await mailbox.get()
                if latest is None or latest.version <= last_version:
                    break

            try:
                snapshot = await asyncio.wait_for(
                    mailbox.wait_for_newer(last_version), timeout=0.1
                )
            except asyncio.TimeoutError:
                continue

            skipped += max(0, snapshot.version - last_version - 1)
            last_version = snapshot.version

            await asyncio.sleep(delay)
            ages.append((time.perf_counter() - snapshot.captured_at) * 1000)
            processed += 1

    producer_task = asyncio.create_task(producer())
    consumer_task = asyncio.create_task(consumer())
    await asyncio.gather(producer_task, consumer_task)

    elapsed = time.perf_counter() - started
    return {
        "captured": captured,
        "processed": processed,
        "skipped": skipped,
        "capture_fps": captured / duration,
        "processing_fps": processed / elapsed,
        "completion_age_p50_ms": percentile(ages, 50),
        "completion_age_p95_ms": percentile(ages, 95),
        "elapsed_seconds": elapsed,
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=10)
    parser.add_argument("--fps", type=float, default=10)
    parser.add_argument("--processing-delay", type=float, default=0.5)
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()

    if min(args.duration, args.fps, args.processing_delay, args.trials) <= 0:
        parser.error("All arguments must be greater than zero")

    print("REAL SCREEN CAPTURE: SEQUENTIAL VS CONCURRENT")
    print("Processing delay is simulated; no LLM inference is measured.")
    print(f"Duration: {args.duration}s | Target FPS: {args.fps}")
    print(f"Processing delay: {args.processing_delay}s | Trials: {args.trials}")
    print("Keep the screen active and perform similar activity in both modes.")

    results = {"sequential": [], "concurrent": []}

    for trial in range(args.trials):
        print(f"\n========== TRIAL {trial + 1}/{args.trials} ==========")
        modes = (
            ("sequential", "concurrent")
            if trial % 2 == 0 else ("concurrent", "sequential")
        )

        for mode in modes:
            if mode == "sequential":
                result = await sequential(
                    args.duration, args.fps, args.processing_delay
                )
            else:
                result = await concurrent_latest(
                    args.duration, args.fps, args.processing_delay
                )
            results[mode].append(result)
            report(mode, result)

    print("\n========== MEDIAN ACROSS TRIALS ==========")
    for mode, trials in results.items():
        print(f"\n{mode.upper()}")
        for key in trials[0]:
            values = [trial[key] for trial in trials]
            print(f"{key}: {statistics.median(values):.2f}")

    print("\nNote: This is a real-screen capture/concurrency experiment.")
    print("It does not measure speech recognition, LLM inference,")
    print("action execution, or end-to-end instruction latency.")


if __name__ == "__main__":
    asyncio.run(main())
