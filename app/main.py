"""Stage 1 smoke test: verify screen and microphone streams concurrently."""
from __future__ import annotations

import asyncio
import time

from app.audio.audio_capture import microphone_chunks
from app.core.latest_frame import LatestFrame
from app.perception.screen_capture import screen_frames


async def observe_screen(mailbox: LatestFrame, seconds: float = 8.0) -> None:
    deadline = time.perf_counter() + seconds
    count = 0
    async for frame, captured_at in screen_frames(fps=5):
        snapshot = await mailbox.publish(frame, captured_at)
        count += 1
        if count == 1:
            print(f"[SCREEN] First frame: {frame.shape[1]}x{frame.shape[0]} pixels")
        if time.perf_counter() >= deadline:
            break
    latest = await mailbox.get()
    print(f"[SCREEN] Captured {count} frames; latest version={latest.version if latest else 0}")


async def listen_microphone(seconds: float = 8.0) -> None:
    deadline = time.perf_counter() + seconds
    chunks = 0
    async for chunk in microphone_chunks():
        chunks += 1
        if chunks == 1:
            print(f"[AUDIO] First chunk: {len(chunk.samples)} samples at {chunk.sample_rate} Hz")
        if time.perf_counter() >= deadline:
            break
    print(f"[AUDIO] Received {chunks} microphone chunks")


async def main() -> None:
    mailbox = LatestFrame()
    print("SkyDive Stage 1 smoke test starting. Screen and microphone access are required.")
    try:
        await asyncio.gather(observe_screen(mailbox), listen_microphone())
    except Exception as exc:
        print(f"[ERROR] {type(exc).__name__}: {exc}")
        print("Check macOS Screen Recording and Microphone permissions, then retry.")
        raise
    print("[OK] Screen and microphone capture ran concurrently.")


if __name__ == "__main__":
    asyncio.run(main())
