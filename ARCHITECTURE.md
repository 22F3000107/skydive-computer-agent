# SkyDive Computer Agent — Architecture

## 1. Overview

SkyDive is a local-first, voice-driven computer agent prototype. It combines screen observation, microphone input, local speech transcription, LLM-based intent interpretation, guarded action execution, and visual feedback.

The prototype focuses on three important behaviours:

- **Multimodal input:** Capture screen frames and microphone audio concurrently.
- **Interruptible intent processing:** Discard outdated model responses and prevent stale action plans from continuing.
- **Human-supervised execution:** Require explicit approval before executing proposed actions.

The current implementation is a functional prototype, not yet a general-purpose computer-use agent. Its action executor supports a limited set of macOS browser-launch and web-search operations.

## 2. High-Level Architecture

```text
                  USER
                   |
          +--------+--------+
          |                 |
     SCREEN INPUT       VOICE INPUT
          |                 |
     Screen Capture     Microphone Capture
          |                 |
     Frame Change       Energy-Based VAD
       Detection             |
          |             Utterance Buffer
     Latest Frame            |
       Mailbox          Local Transcription
          |             (whisper.cpp)
          |                 |
          +--------+--------+
                   |
              Intent State
           (versioned updates)
                   |
          Local LLM Interpretation
              (Ollama)
                   |
             Action Parser
                   |
          Structured Action Plan
                   |
            Human Approval
                   |
             Action Executor
                   |
          macOS Application / URL
                   |
           Screen Verification
                   |
             Visual Feedback
```

## 3. Main Components

### 3.1 Screen Capture and Observation

**Files:**
- `app/perception/screen_capture.py`
- `app/perception/change_detector.py`
- `app/perception/screen_observer.py`
- `app/core/latest_frame.py`

The screen capture component obtains desktop frames using `mss`.

The change detector reduces frame dimensions for comparison, converts frames to grayscale, and calculates mean absolute pixel difference. A configurable threshold determines whether a frame is considered meaningfully different.

The `LatestFrame` component acts as a one-slot mailbox so consumers can access the latest available frame without accumulating an unbounded backlog of old frames.

**Current limitation:** The perception pipeline detects visual changes. It does not yet identify UI elements, understand page content, or determine whether a requested task was semantically completed.

### 3.2 Audio Capture and Voice Activity Detection

**Files:**
- `app/audio/audio_capture.py`
- `app/audio/vad.py`

Microphone audio is captured using `sounddevice`, with audio represented as chunks.

The capture implementation uses a bounded asynchronous queue. When the queue is full, older chunks can be dropped to prevent an ever-growing backlog.

Voice activity detection currently uses audio RMS energy:

- Detect speech activity using an energy threshold.
- Track the beginning of an utterance.
- Accumulate speech and silence chunks.
- Finalize an utterance after the configured silence duration.
- Apply pre-roll and maximum-buffer limits.

**Current limitation:** This is basic energy-based VAD, not a neural speech-activity model. Background noise and quiet speech can affect detection.

### 3.3 Local Speech Transcription

**File:** `app/intelligence/whisper_cpp_transcriber.py`

The prototype uses `whisper.cpp` with the local `base.en` model to transcribe recorded utterances.

The transcriber:
1. Receives audio samples.
2. Converts them into a temporary WAV file.
3. Runs the local Whisper executable.
4. Returns the transcription as a final transcript.
5. Removes the temporary audio file.

No paid transcription API is required.

**Current limitation:** Transcription is performed on completed utterances. Recognition quality and latency depend on audio quality, model warm-up, and hardware resources.

### 3.4 Intent State and Interruption Handling

**Files:**
- `app/intelligence/intent_state.py`
- `app/intelligence/intent_engine.py`

The intent state maintains a version number for the current instruction.

When a new instruction or cancellation updates the state, the version increments. An inference result is accepted only if it still belongs to the current version.

The intent engine checks whether its request is current before and after model inference. This prevents a delayed response to an older instruction from being treated as the latest plan.

This mechanism is important because model inference can take longer than the time between user instructions.

### 3.5 Local LLM and Action Parsing

**Files:**
- `app/intelligence/ollama_client.py`
- `app/intelligence/action_parser.py`

The prototype uses Ollama to run the local `qwen2.5:1.5b` model.

The LLM converts a natural-language instruction into a structured action plan.

The parser:
- Parses JSON model output, including output wrapped in Markdown code fences.
- Validates the expected top-level fields.
- Limits plans to a maximum of five actions.
- Allows only supported action types.
- Validates supported browser application names and search queries.

Currently supported action types:

- `open_application`
- `search`

The parser rejects unsupported or malformed actions instead of passing arbitrary model-generated commands to the operating system.

### 3.6 Human Approval and Action Execution

**Files:**
- `app/execution/action_executor.py`
- `app/execution/approval_demo.py`
- `app/execution/replacement_orchestrator.py`

The executor supports two execution modes:

- **Dry run:** Display the actions that would be executed without performing them.
- **Approved execution:** Execute supported actions only after explicit user approval.

The current implementation uses macOS commands to open an allowlisted browser application and open a Google search URL.

The asynchronous executor checks whether the plan is still current before each action. If a newer instruction supersedes the plan, execution stops before the next action.

The executor also prepares action sequences before execution:
- A search action already opens Google Chrome, so a redundant Chrome-launch action is removed.
- A plan combining a search with a conflicting browser launch, such as Safari, is rejected.
- Unsupported or conflicting combinations are not silently reordered.

An action already launched by the operating system may still finish; the prototype cannot undo an action that has already started.

### 3.7 Visual Action Verification

**File:** `app/perception/action_verifier.py`

The verifier captures a baseline screenshot before execution and compares subsequent frames against it.

It reports whether a significant visual change was detected, along with a change score and elapsed observation time.

This provides basic visual feedback after an action.

**Important limitation:** A visual change does not prove that the requested task succeeded. Semantic verification would require understanding the resulting UI state or page content.

## 4. Voice-Triggered Cancellation and Instruction Replacement

**Files:**
- `app/execution/voice_interruption_demo.py`
- `app/execution/replacement_orchestrator.py`
- `app/intelligence/intent_state.py`
- `app/intelligence/intent_engine.py`

The integrated voice demonstration supports both cancellation and replacement instructions while an approved plan is executing.

### 4.1 Cancellation

The cancellation flow is:

1. The user approves an initial action plan.
2. The microphone listener continues capturing audio during execution.
3. VAD identifies a completed utterance.
4. A background worker transcribes the utterance using local whisper.cpp.
5. Recognized cancellation phrases, including "stop", "cancel", "abort", and "nevermind", update the intent state.
6. The intent version increments, invalidating the current plan.
7. The executor checks the version before its next action and stops if the plan is outdated.

### 4.2 Replacement instructions

When the user speaks a new instruction instead of a cancellation:

1. The transcription worker publishes the new instruction and updates the versioned intent state.
2. The currently executing plan becomes stale.
3. The executor stops before starting another action from that plan.
4. The replacement orchestrator receives the instruction event.
5. The intent engine asks the local LLM to interpret the replacement instruction.
6. The new plan is validated and displayed for explicit user approval.
7. The orchestrator checks that the replacement is still current.
8. Only then does it execute the approved replacement plan.

The replacement orchestrator coordinates execution and incoming instruction events so that an executing task can be superseded without automatically executing an unapproved replacement.

### 4.3 Execution boundary

Intent versioning prevents stale actions from starting after a newer instruction is accepted. However, an action already running in an operating-system subprocess may finish. The prototype does not guarantee rollback or termination of an action already underway.

A live demonstration successfully replaced an initial browser-search instruction with a new search instruction. The old plan was invalidated, the replacement was interpreted, approval was requested again, and the replacement plan executed.

**Current limitations:** Speech recognition can misinterpret instructions. VAD thresholds may affect utterance detection. Bounded queues can drop audio when overloaded. Replacement latency has not been established as a guaranteed real-time metric.

## 5. Concurrency and Latency Considerations

The system uses asynchronous tasks and bounded queues to keep input processing responsive.

Key design decisions include:

- Keep screen capture and microphone capture independent.
- Use a latest-frame mailbox rather than queueing every screen frame.
- Use bounded audio queues to limit backlog.
- Run blocking transcription and action operations outside the main asynchronous event loop.
- Discard outdated LLM responses using intent versions.
- Check plan validity immediately before each action.

The prototype has not yet established a comprehensive latency benchmark. Individual observations are not sufficient to claim a guaranteed response time or sustained real-time performance.

## 6. Safety and Scope

Current safeguards include:

- Explicit user approval before execution.
- Dry-run support.
- Allowlisted application names.
- Restricted action types.
- Search query validation.
- Intent version checks before execution steps.
- Stopping execution when the plan becomes stale.

The current prototype does not provide arbitrary desktop control, semantic UI grounding, reliable coordinate-based interaction, or guaranteed rollback of already-started actions.

## 7. Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| Screen capture | mss |
| Image processing | OpenCV, NumPy |
| Audio capture | sounddevice |
| Voice activity detection | RMS energy-based VAD |
| Speech transcription | whisper.cpp, Whisper base.en |
| Local LLM runtime | Ollama |
| Intent model | Qwen 2.5 1.5B |
| Async processing | asyncio |
| Operating system integration | macOS `open` command |
| Testing | Python unittest |

## 8. Future Improvements

Potential next development steps:

1. Add semantic screen understanding and UI element identification.
2. Add safe mouse and keyboard interaction with explicit action boundaries.
3. Verify task completion using UI state rather than pixel changes alone.
4. Improve VAD and handling of overlapping or noisy speech.
5. Add queue-overflow metrics and more robust interruption tests.
6. Benchmark end-to-end latency, model inference time, transcription time, and interruption response time.
7. Compare the asynchronous architecture against a sequential screenshot–inference–action baseline.

## 9. Summary

SkyDive demonstrates a local-first architecture for voice-driven computer interaction, with concurrent input capture, local speech transcription, structured intent interpretation, human-approved execution, visual change detection, and voice-triggered cancellation and replacement of stale action plans.

Its central design principle is that a new instruction must be able to invalidate an older plan before that plan continues executing.