"""Repeated controlled benchmark of sequential vs latest-frame processing.

Synthetic frames and simulated processing delays.
Not a real screen-capture or LLM benchmark.
"""

import argparse
import asyncio
import json
import statistics
import time

from app.core.latest_frame import LatestFrame


def percentile(values, p):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = (len(ordered) - 1) * p
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = index - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def summarize(name, captured, processed, skipped, start_ages,
              completion_ages, processing_times, elapsed,
              capture_elapsed=None):
    if capture_elapsed is None:
        capture_elapsed = elapsed
    return {
        "name": name,
        "captured": captured,
        "processed": processed,
        "skipped": skipped,
        "capture_fps": captured / capture_elapsed,
        "processing_fps": processed / elapsed,
        "start_age_p50_ms": percentile(start_ages, 0.50),
        "start_age_p95_ms": percentile(start_ages, 0.95),
        "start_age_max_ms": max(start_ages, default=0),
        "completion_age_p50_ms": percentile(completion_ages, 0.50),
        "completion_age_p95_ms": percentile(completion_ages, 0.95),
        "processing_p50_ms": percentile(processing_times, 0.50),
        "processing_p95_ms": percentile(processing_times, 0.95),
        "elapsed_seconds": elapsed,
        "capture_elapsed_seconds": capture_elapsed,
    }


async def sequential(duration, producer_fps, processing_delay):
    interval = 1.0 / producer_fps
    started = time.perf_counter()
    captured = processed = 0
    start_ages = []
    completion_ages = []
    processing_times = []

    while time.perf_counter() - started < duration:
        captured_at = time.perf_counter()
        captured += 1

        process_started = time.perf_counter()
        start_ages.append((process_started - captured_at) * 1000)

        await asyncio.sleep(processing_delay)

        finished = time.perf_counter()
        processing_times.append((finished - process_started) * 1000)
        completion_ages.append((finished - captured_at) * 1000)
        processed += 1

        remaining = interval - (finished - captured_at)
        if remaining > 0:
            await asyncio.sleep(remaining)

    elapsed = time.perf_counter() - started
    return summarize(
        "Sequential", captured, processed, 0,
        start_ages, completion_ages, processing_times, elapsed
    )


async def concurrent_latest(duration, producer_fps, processing_delay):
    """Capture continuously, then gracefully drain the latest pending frame."""
    mailbox = LatestFrame()
    interval = 1.0 / producer_fps
    producer_done = asyncio.Event()
    producer_finished_at = None

    captured = 0
    processed = 0
    last_version = 0
    skipped = 0
    start_ages = []
    completion_ages = []
    processing_times = []

    async def producer():
        nonlocal captured, producer_finished_at
        next_capture = time.perf_counter()
        deadline = next_capture + duration

        while time.perf_counter() < deadline:
            delay = next_capture - time.perf_counter()
            if delay > 0:
                await asyncio.sleep(delay)

            if time.perf_counter() >= deadline:
                break

            captured += 1
            await mailbox.publish(captured, time.perf_counter())
            next_capture += interval

        producer_finished_at = time.perf_counter()
        producer_done.set()

    async def consumer():
        nonlocal processed, skipped, last_version

        while True:
            snapshot = await mailbox.wait_for_newer(last_version)

            skipped += max(0, snapshot.version - last_version - 1)
            last_version = snapshot.version

            process_started = time.perf_counter()
            start_ages.append(
                (process_started - snapshot.captured_at) * 1000
            )

            await asyncio.sleep(processing_delay)

            finished = time.perf_counter()
            processing_times.append(
                (finished - process_started) * 1000
            )
            completion_ages.append(
                (finished - snapshot.captured_at) * 1000
            )
            processed += 1

            # Once the producer has stopped, finish the newest available
            # frame before exiting. This avoids cancelling active work.
            if producer_done.is_set():
                latest = await mailbox.get()
                if latest is None or last_version >= latest.version:
                    break

    started = time.perf_counter()
    producer_task = asyncio.create_task(producer())
    consumer_task = asyncio.create_task(consumer())

    await producer_task
    await consumer_task

    elapsed = time.perf_counter() - started
    assert producer_finished_at is not None
    capture_elapsed = producer_finished_at - started

    # Include the final drain in processing, but use the configured
    # capture window when calculating capture and processing rates.
    skipped_from_counts = captured - processed
    assert skipped == skipped_from_counts, (
        f"Frame accounting mismatch: captured={captured}, "
        f"processed={processed}, skipped_by_versions={skipped}"
    )

    return summarize(
        "Concurrent latest-frame", captured, processed, skipped,
        start_ages, completion_ages, processing_times, elapsed,
        capture_elapsed=capture_elapsed
    )


def print_result(result):
    print(f"\n--- {result['name']} ---")
    print(f"Captured:                 {result['captured']}")
    print(f"Processed:                {result['processed']}")
    print(f"Skipped:                  {result['skipped']}")
    print(f"Capture FPS:              {result['capture_fps']:.2f}")
    print(f"Processing FPS:           {result['processing_fps']:.2f}")
    print(f"Start age P50:            {result['start_age_p50_ms']:.2f} ms")
    print(f"Start age P95:            {result['start_age_p95_ms']:.2f} ms")
    print(f"Start age max:            {result['start_age_max_ms']:.2f} ms")
    print(f"Completion age P50:       {result['completion_age_p50_ms']:.2f} ms")
    print(f"Completion age P95:       {result['completion_age_p95_ms']:.2f} ms")
    print(f"Processing duration P50:  {result['processing_p50_ms']:.2f} ms")
    print(f"Processing duration P95:  {result['processing_p95_ms']:.2f} ms")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=10)
    parser.add_argument("--producer-fps", type=float, default=30)
    parser.add_argument("--processing-delay", type=float, default=0.5)
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()

    if min(args.duration, args.producer_fps,
           args.processing_delay, args.trials) <= 0:
        parser.error("All arguments must be greater than zero")

    print("REPEATED CONTROLLED FRAME PIPELINE BENCHMARK")
    print("Synthetic frames; simulated processing delay.")
    print(f"Duration per trial: {args.duration}s")
    print(f"Producer target: {args.producer_fps} FPS")
    print(f"Processing delay: {args.processing_delay}s")
    print(f"Trials: {args.trials}")

    results = {"Sequential": [], "Concurrent latest-frame": []}

    for trial in range(args.trials):
        print(f"\n========== TRIAL {trial + 1}/{args.trials} ==========")

        # Alternate order to reduce systematic first-run bias.
        order = (
            ("sequential", "concurrent")
            if trial % 2 == 0
            else ("concurrent", "sequential")
        )

        for mode in order:
            if mode == "sequential":
                result = await sequential(
                    args.duration, args.producer_fps,
                    args.processing_delay
                )
            else:
                result = await concurrent_latest(
                    args.duration, args.producer_fps,
                    args.processing_delay
                )

            results[result["name"]].append(result)
            print_result(result)

    print("\n========== AGGREGATE RESULTS ==========")

    for name, trials in results.items():
        print(f"\n{name}")
        for key in (
            "capture_fps",
            "processing_fps",
            "skipped",
            "start_age_p50_ms",
            "start_age_p95_ms",
            "completion_age_p50_ms",
            "completion_age_p95_ms",
        ):
            values = [trial[key] for trial in trials]
            print(
                f"{key}: median={statistics.median(values):.2f}, "
                f"min={min(values):.2f}, max={max(values):.2f}"
            )

    output = {
        "configuration": vars(args),
        "results": results,
    }

    with open("benchmarks/latest_frame_results.json", "w") as file:
        json.dump(output, file, indent=2)

    print("\nRaw results saved to benchmarks/latest_frame_results.json")


if __name__ == "__main__":
    asyncio.run(main())
