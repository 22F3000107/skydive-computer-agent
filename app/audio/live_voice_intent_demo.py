"""Live microphone -> VAD -> Whisper -> versioned intent state."""
from __future__ import annotations

import asyncio
from collections import deque

import numpy as np

from app.audio.audio_capture import microphone_chunks
from app.audio.vad import VoiceActivityDetector
from app.intelligence.intent_state import IntentState
from app.intelligence.whisper_cpp_transcriber import WhisperCppTranscriber


async def main(duration_seconds: float = 60.0):
    sample_rate = 16000
    chunk_seconds = 0.25

    vad = VoiceActivityDetector(
        threshold=0.015,
        silence_chunks_to_end=3,
        min_speech_chunks=2,
    )

    transcriber = WhisperCppTranscriber(
        threads=4,
        timeout_seconds=30,
        server_url="http://127.0.0.1:8080",
    )

    intent_state = IntentState()

    # Keep the two chunks preceding VAD confirmation.
    pre_roll = deque(maxlen=2)
    utterance_chunks = []

    max_chunks = int(15 / chunk_seconds)
    completed = 0

    print("SkyDive live voice-to-intent demo")
    print(f"Listening for {duration_seconds:.0f} seconds.")
    print("Speak an instruction, then pause briefly.")
    print("Example: Open Google Chrome and search for Python tutorials.")
    print("Press Ctrl+C to stop.\n")

    loop = asyncio.get_running_loop()
    start_time = loop.time()

    async for chunk in microphone_chunks(
        sample_rate=sample_rate,
        chunk_seconds=chunk_seconds,
        queue_size=8,
    ):
        pre_roll.append(chunk.samples)

        result = vad.process(chunk.samples)

        if result.started:
            utterance_chunks = list(pre_roll)
            print(f"\n[VOICE] Speech started (RMS={result.rms:.4f})")

        elif result.is_speech:
            utterance_chunks.append(chunk.samples)

        if len(utterance_chunks) > max_chunks:
            # Bound memory use during unusually long utterances.
            utterance_chunks.pop(0)

        if result.ended:
            print("[VOICE] Speech ended. Transcribing locally...")

            if utterance_chunks:
                audio = np.concatenate(utterance_chunks, axis=0)

                try:
                    transcript = await transcriber.transcribe(
                        audio,
                        sample_rate,
                    )

                    text = transcript.text.strip()

                    if text:
                        intent = await intent_state.update(text)
                        completed += 1

                        print(f"[TRANSCRIPT] {text}")
                        print(
                            f"[INTENT] Updated to version "
                            f"{intent.version}: {intent.text}"
                        )
                    else:
                        print("[VOICE] No words recognized.")

                except Exception as exc:
                    print(f"[ERROR] Transcription failed: {exc}")

            utterance_chunks = []
            pre_roll.clear()

        if loop.time() - start_time >= duration_seconds:
            break

    print("\n--- Live voice demo summary ---")
    print(f"Completed transcriptions: {completed}")

    current = intent_state.current
    if current:
        print(f"Latest intent version: {current.version}")
        print(f"Latest intent: {current.text}")
    else:
        print("No complete voice instruction was recognized.")

    print("[OK] Live voice-to-intent demo finished.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped by user.")
