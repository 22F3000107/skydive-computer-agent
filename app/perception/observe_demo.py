"""Run the Stage 2 screen observer for a short verification session."""
from __future__ import annotations

import asyncio

from app.core.latest_frame import LatestFrame
from app.perception.screen_observer import ObserverStats, observe_screen


async def main() -> None:
    mailbox = LatestFrame()
    stats = ObserverStats()
    stop_event = asyncio.Event()
    print("SkyDive Stage 2 screen observer starting (12 seconds).")
    task = asyncio.create_task(
        observe_screen(mailbox, stats, stop_event, fps=5.0, change_threshold=3.0)
    )
    try:
        await asyncio.sleep(12)
    finally:
        stop_event.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    latest = await mailbox.get()
    print("\n--- Stage 2 results ---")
    print(f"Frames observed:       {stats.frames_seen}")
    print(f"Changed frames:        {stats.changed_frames}")
    print(f"Observed capture FPS:  {stats.observed_fps:.2f}")
    print(f"Last change score:     {stats.last_change_score:.3f}")
    print(f"Last publish time:     {stats.last_publish_duration_ms:.3f} ms")
    if latest is not None:
        print(f"Latest frame version:  {latest.version}")
        print(f"Latest frame shape:    {latest.frame.shape}")
    else:
        print("Latest frame:          not available")
    print("[OK] Stage 2 observer completed.")


if __name__ == "__main__":
    asyncio.run(main())
