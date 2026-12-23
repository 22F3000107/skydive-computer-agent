"""Live microphone VAD demo. Speak naturally, then pause to end an utterance."""
from __future__ import annotations
import asyncio
import numpy as np
from app.audio.audio_capture import microphone_chunks
from app.audio.vad import VoiceActivityDetector

async def main(duration_seconds: float = 15.0):
    vad = VoiceActivityDetector(threshold=0.015, silence_chunks_to_end=3, min_speech_chunks=2)
    print(f"SkyDive Stage 3 microphone VAD running for {duration_seconds:.0f}s.")
    print("Speak for a few seconds, pause, then speak again. Ctrl+C to stop early.\n")
    start = asyncio.get_running_loop().time()
    speech_chunks = 0
    utterances = 0
    async for chunk in microphone_chunks(sample_rate=16000, chunk_seconds=0.25, queue_size=8):
        result = vad.process(chunk.samples)
        if result.is_speech:
            speech_chunks += 1
        if result.started:
            print(f"[VOICE] Speech started (RMS={result.rms:.4f})")
        if result.ended:
            utterances += 1
            print(f"[VOICE] Utterance ended. Total completed: {utterances}")
        if asyncio.get_running_loop().time() - start >= duration_seconds:
            break
    print("\n--- Stage 3 VAD results ---")
    print(f"Speech-active chunks: {speech_chunks}")
    print(f"Completed utterances: {utterances}")
    print("[OK] Microphone VAD demo completed.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped by user.")
