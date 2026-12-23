"""Demonstrate voice-triggered cancellation of an executing action plan."""

from __future__ import annotations

import asyncio
import re
import time
from collections import deque

import numpy as np

from app.audio.audio_capture import microphone_chunks
from app.audio.vad import VoiceActivityDetector
from app.execution.action_executor import ActionExecutor
from app.intelligence.intent_state import IntentState
from app.intelligence.intent_engine import IntentEngine
from app.intelligence.ollama_client import OllamaClient
from app.intelligence.whisper_cpp_transcriber import WhisperCppTranscriber


SAMPLE_RATE = 16000
CHUNK_SECONDS = 0.25
VAD_THRESHOLD = 0.015


def is_cancellation_command(text: str) -> bool:
    """Accept explicit cancellation phrases, not arbitrary speech."""
    pattern = r"\b(cancel|stop|abort|interrupt)\b|never\s+mind|nevermind"
    return bool(re.search(pattern, text.lower()))


class SlowDemoExecutor(ActionExecutor):
    """Adds a delay before each action for interruption testing."""

    def _execute_action(self, action, *args, **kwargs):
        print(f"[DEMO] Waiting before action: {action.type}")
        time.sleep(25)
        return super()._execute_action(action, *args, **kwargs)


async def capture_utterances(
    audio_queue: asyncio.Queue,
    stop_event: asyncio.Event,
):
    """Keep processing microphone chunks while transcription runs."""

    vad = VoiceActivityDetector(
        threshold=VAD_THRESHOLD,
        silence_chunks_to_end=3,
        min_speech_chunks=2,
    )

    pre_roll = deque(maxlen=2)
    utterance_chunks = []
    max_chunks = int(15 / CHUNK_SECONDS)

    print("[VOICE] Microphone listener started.")
    print("[VOICE] Say: Cancel the current task.")

    try:
        async for chunk in microphone_chunks(
            sample_rate=SAMPLE_RATE,
            chunk_seconds=CHUNK_SECONDS,
            queue_size=16,
        ):
            if stop_event.is_set():
                break

            pre_roll.append(chunk.samples)
            result = vad.process(chunk.samples)

            if result.started:
                utterance_chunks = list(pre_roll)
                print(f"\n[VOICE] Speech detected (RMS={result.rms:.4f})")

            elif result.is_speech:
                utterance_chunks.append(chunk.samples)

            if len(utterance_chunks) > max_chunks:
                utterance_chunks.pop(0)

            if result.ended:
                if utterance_chunks:
                    audio = np.concatenate(utterance_chunks, axis=0)

                    try:
                        audio_queue.put_nowait(audio)
                        print("[VOICE] Utterance queued for transcription.")
                    except asyncio.QueueFull:
                        print("[VOICE] Transcription queue full; utterance dropped.")

                utterance_chunks = []
                pre_roll.clear()

    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(f"[VOICE ERROR] Microphone capture failed: {exc}")


async def transcription_worker(
    audio_queue: asyncio.Queue,
    transcriber: WhisperCppTranscriber,
    state: IntentState,
    interrupt_event: asyncio.Event,
    stop_event: asyncio.Event,
):
    """Transcribe queued audio without blocking microphone capture."""

    while not stop_event.is_set():
        try:
            audio = await asyncio.wait_for(
                audio_queue.get(),
                timeout=0.25,
            )
        except asyncio.TimeoutError:
            continue

        try:
            print("[WHISPER] Transcribing locally...")

            transcript = await transcriber.transcribe(
                audio,
                SAMPLE_RATE,
            )

            text = transcript.text.strip()

            if not text:
                print("[WHISPER] No words recognized.")
                continue

            print(f"[TRANSCRIPT] {text}")

            if stop_event.is_set():
                print("[VOICE] Execution has already finished; ignoring transcript.")
                return

            if is_cancellation_command(text):
                new_intent = await state.update(text)

                print(
                    f"[INTERRUPT] Cancellation recognized. "
                    f"Intent version: {new_intent.version}"
                )

                interrupt_event.set()
                return

            print("[VOICE] Not an explicit cancellation command; ignored.")

        except Exception as exc:
            print(f"[WHISPER ERROR] {exc}")


async def main():
    state = IntentState()
    engine = IntentEngine(OllamaClient(), state)

    initial_text = (
        "Open Google Chrome and search for Python tutorials"
    )

    print("SkyDive: Voice-triggered interruption demo")
    print("\n[STEP 1] Preparing initial instruction...")

    intent = await state.update(initial_text)
    result = await engine.interpret(intent)

    if result is None:
        print("[ERROR] Initial instruction became outdated.")
        return

    print("\n[STEP 2] Proposed actions:")

    for index, action in enumerate(result.plan.actions, 1):
        print(f"{index}. {action.type}: {action.value}")

    approval = input(
        "\nApprove these actions? Type YES: "
    ).strip()

    if approval != "YES":
        print("[CANCELLED] User did not approve execution.")
        return

    if not state.is_current(result.version):
        print("[CANCELLED] Initial instruction is outdated.")
        return

    audio_queue = asyncio.Queue(maxsize=1)
    stop_event = asyncio.Event()
    interrupt_event = asyncio.Event()

    transcriber = WhisperCppTranscriber(
        threads=4,
        timeout_seconds=30,
    )

    executor = SlowDemoExecutor(dry_run=False)

    print("\n[STEP 3] Starting microphone and execution.")
    print("Speak clearly and say: Cancel the current task.")
    print("The first action may already complete; the next should be stopped.")

    capture_task = asyncio.create_task(
        capture_utterances(audio_queue, stop_event)
    )

    worker_task = asyncio.create_task(
        transcription_worker(
            audio_queue,
            transcriber,
            state,
            interrupt_event,
            stop_event,
        )
    )

    execution_task = asyncio.create_task(
        executor.execute_async(
            result.plan,
            approved=True,
            is_current=lambda: state.is_current(result.version),
        )
    )

    interrupt_wait_task = asyncio.create_task(
        interrupt_event.wait()
    )

    try:
        await asyncio.wait(
            {execution_task, interrupt_wait_task},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if interrupt_event.is_set():
            print("\n[INTERRUPT] Old execution plan marked as outdated.")
        else:
            print("\n[INFO] Execution finished before a voice interruption.")

        outcomes = await execution_task

    finally:
        stop_event.set()

        capture_task.cancel()
        await asyncio.gather(
            capture_task,
            return_exceptions=True,
        )

        # Let an already-running transcription finish cleanly.
        try:
            await asyncio.wait_for(worker_task, timeout=32)
        except asyncio.TimeoutError:
            worker_task.cancel()
            await asyncio.gather(
                worker_task,
                return_exceptions=True,
            )

        if not interrupt_wait_task.done():
            interrupt_wait_task.cancel()

        await asyncio.gather(
            interrupt_wait_task,
            return_exceptions=True,
        )

    print("\n--- Execution results ---")

    for outcome in outcomes:
        status = "SUCCESS" if outcome.success else "STOPPED/FAILED"
        print(f"[{status}] {outcome.message}")

    if state.is_current(result.version):
        print("\n[RESULT] Original plan finished without interruption.")
    else:
        print("\n[RESULT] Original plan was superseded by voice input.")

    print("[OK] Voice interruption demo finished.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped by user.")
