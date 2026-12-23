"""Bounded microphone chunk capture. No transcription or network calls yet."""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import sounddevice as sd
import numpy as np


@dataclass(frozen=True)
class AudioChunk:
    samples: np.ndarray
    sample_rate: int
    captured_at: float


async def microphone_chunks(sample_rate: int = 16000, chunk_seconds: float = 0.5,
                            queue_size: int = 4):
    """Yield recent microphone chunks; discard oldest chunk on overload."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[AudioChunk] = asyncio.Queue(maxsize=queue_size)
    frames_per_chunk = int(sample_rate * chunk_seconds)

    def callback(indata, frames, time_info, status):
        chunk = AudioChunk(indata.copy(), sample_rate, time.perf_counter())
        def enqueue():
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(chunk)
            except asyncio.QueueFull:
                pass
        loop.call_soon_threadsafe(enqueue)

    with sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32",
                        blocksize=frames_per_chunk, callback=callback):
        while True:
            yield await queue.get()
