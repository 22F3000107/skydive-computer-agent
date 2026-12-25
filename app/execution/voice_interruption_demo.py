"""Live voice-triggered cancellation and replacement demo."""

from __future__ import annotations

import asyncio
import re
import time
from collections import deque

import numpy as np

from app.audio.audio_capture import microphone_chunks
from app.audio.vad import VoiceActivityDetector
from app.execution.action_executor import ActionExecutor
from app.execution.replacement_orchestrator import (
    InstructionEvent,
    run_replacement_loop,
)
from app.intelligence.intent_state import IntentState
from app.intelligence.intent_engine import IntentEngine
from app.intelligence.ollama_client import OllamaClient
from app.intelligence.whisper_cpp_transcriber import WhisperCppTranscriber


SAMPLE_RATE = 16000
CHUNK_SECONDS = 0.25
VAD_THRESHOLD = 0.015


def is_cancellation_command(text: str) -> bool:
    """Recognize explicit cancellation phrases."""
    pattern = r"\b(cancel|stop|abort|interrupt)\b|never\s+mind|nevermind"
    return bool(re.search(pattern, text.lower()))


def is_usable_transcript(text: str) -> bool:
    """Reject empty audio markers and obvious non-speech descriptions."""
    cleaned = text.strip()

    if not cleaned:
        return False

    normalized = cleaned.lower().strip(" .,!?:;")

    rejected_outputs = {
        "[blank_audio]",
        "(blank audio)",
        "(clapping)",
        "(whistles)",
        "(whistling)",
        "(air whooshing)",
        "(dramatic music)",
        "(ominous music)",
        "(wind blowing)",
        "(knocking)",
    }

    if normalized in rejected_outputs:
        return False

    # Whisper often represents non-speech sounds as short descriptions
    # enclosed entirely in parentheses.
    if re.fullmatch(r"\([^()]{1,80}\)", cleaned):
        return False

    return True


class SlowDemoExecutor(ActionExecutor):
    """Add a delay so voice instructions can arrive during execution."""

    def _execute_action(self, action, *args, **kwargs):
        print(f"[DEMO] Waiting before action: {action.type}")
        time.sleep(25)
        return super()._execute_action(action, *args, **kwargs)


async def capture_utterances(
    audio_queue: asyncio.Queue,
    stop_event: asyncio.Event,
):
    """Capture microphone audio continuously."""

    vad = VoiceActivityDetector(
        threshold=VAD_THRESHOLD,
        silence_chunks_to_end=6,
        min_speech_chunks=2,
    )

    pre_roll = deque(maxlen=2)
    utterance_chunks = []
    max_chunks = int(15 / CHUNK_SECONDS)

    print("[VOICE] Microphone listener started.")
    print("[VOICE] You can say a new instruction or say 'cancel the current task'.")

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
                    duration = len(audio) / SAMPLE_RATE

                    if duration < 1.25:
                        print(
                            f"[VOICE] Short audio rejected "
                            f"({duration:.2f}s; minimum 1.25s)."
                        )
                    else:
                        try:
                            audio_queue.put_nowait(audio)
                            print(
                                f"[VOICE] Utterance queued "
                                f"({duration:.2f}s)."
                            )
                        except asyncio.QueueFull:
                            print("[VOICE] Queue full; utterance dropped.")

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
    instruction_queue: asyncio.Queue,
    stop_event: asyncio.Event,
):
    """Transcribe speech and publish cancellation or replacement events."""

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

            if not is_usable_transcript(text):
                print(
                    f"[WHISPER] Non-speech or empty output rejected: {text!r}"
                )
                continue

            print(f"[TRANSCRIPT] {text}")

            if stop_event.is_set():
                print("[VOICE] Demo is ending; transcript ignored.")
                return

            cancellation = is_cancellation_command(text)

            # Updating state immediately makes the currently executing
            # plan stale before the orchestrator processes the queue.
            new_intent = await state.update(text)

            event = InstructionEvent(
                intent=new_intent,
                cancellation=cancellation,
            )

            try:
                instruction_queue.put_nowait(event)
            except asyncio.QueueFull:
                print("[VOICE] Instruction queue full; event dropped.")
                continue

            if cancellation:
                print("[INTERRUPT] Cancellation event published.")
            else:
                print("[REPLACEMENT] New instruction published.")

        except Exception as exc:
            print(f"[WHISPER ERROR] {exc}")


async def approve_replacement(result) -> bool:
    """Show a replacement plan and request explicit human approval."""

    print("\n[APPROVAL] New instruction interpreted.")
    print(f"[INTENT] {result.plan.intent}")

    print("[PROPOSED ACTIONS]")
    for index, action in enumerate(result.plan.actions, 1):
        print(f"{index}. {action.type}: {action.value}")

    approval = await asyncio.to_thread(
        input,
        "\nApprove replacement? Type YES: ",
    )

    return approval.strip() == "YES"


async def main():
    state = IntentState()
    engine = IntentEngine(OllamaClient(), state)

    initial_text = "Open Google Chrome and search for Python tutorials"

    print("SkyDive: Live voice cancellation and replacement demo")
    print("\n[STEP 1] Preparing initial instruction...")

    intent = await state.update(initial_text)
    initial_result = await engine.interpret(intent)

    if initial_result is None:
        print("[ERROR] Initial instruction became outdated.")
        return

    print("\n[STEP 2] Proposed initial actions:")
    for index, action in enumerate(initial_result.plan.actions, 1):
        print(f"{index}. {action.type}: {action.value}")

    approval = input("\nApprove initial actions? Type YES: ").strip()

    if approval != "YES":
        print("[CANCELLED] Initial plan was not approved.")
        return

    if not state.is_current(initial_result.version):
        print("[CANCELLED] Initial instruction is outdated.")
        return

    audio_queue = asyncio.Queue(maxsize=2)
    instruction_queue = asyncio.Queue(maxsize=5)
    stop_event = asyncio.Event()

    transcriber = WhisperCppTranscriber(
        threads=4,
        timeout_seconds=30,
        server_url="http://127.0.0.1:8080",
    )

    # The delay makes it easier to test interruption. Actions still
    # require approval, and an action already in progress cannot be undone.
    executor = SlowDemoExecutor(dry_run=False)

    print("\n[STEP 3] Starting live voice and execution.")
    print("\nTry saying:")
    print("  'Actually, search for computer-use AI agents.'")
    print("Or:")
    print("  'Cancel the current task.'")
    print("\nThe replacement plan will require a separate YES approval.")

    capture_task = asyncio.create_task(
        capture_utterances(audio_queue, stop_event)
    )

    worker_task = asyncio.create_task(
        transcription_worker(
            audio_queue,
            transcriber,
            state,
            instruction_queue,
            stop_event,
        )
    )

    try:
        outcomes = await run_replacement_loop(
            initial_result=initial_result,
            instruction_queue=instruction_queue,
            state=state,
            engine=engine,
            executor=executor,
            approve=approve_replacement,
        )

    finally:
        stop_event.set()

        capture_task.cancel()
        await asyncio.gather(
            capture_task,
            return_exceptions=True,
        )

        try:
            await asyncio.wait_for(worker_task, timeout=32)
        except asyncio.TimeoutError:
            worker_task.cancel()
            await asyncio.gather(
                worker_task,
                return_exceptions=True,
            )

    print("\n--- Execution results ---")

    for outcome in outcomes:
        status = "SUCCESS" if outcome.success else "STOPPED/FAILED"
        print(f"[{status}] {outcome.message}")

    print("\n[OK] Voice cancellation/replacement demo finished.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped by user.")
