# SkyDive Computer Agent — Architecture

## 1. Overview

SkyDive is a local-first, voice-driven computer agent prototype. It combines screen observation, microphone input, local speech transcription, LLM-based intent interpretation, guarded action execution, and visual feedback.

The prototype focuses on three important behaviours:

- **Multimodal input:** Capture screen frames and microphone audio concurrently.
- **Interruptible intent processing:** Discard outdated model responses and prevent stale action plans from continuing.
- **Human-supervised execution:** Require explicit approval before executing proposed actions.

The current implementation is a functional prototype, not yet a general-purpose computer-use agent. Its action executor supports a limited set of macOS browser-launch and web-search operations.


## 2. High-Level Architecture

The prototype contains two separate processing paths: screen perception and voice-driven instruction execution.

### 2.1 Screen perception

```text
USER DESKTOP
     |
     v
Screen Capture (mss)
     |
     v
Frame Change Detection (OpenCV)
     |
     v
Latest-Frame Mailbox
     |
     v
Visual Change Observation
```

This path captures desktop frames and detects visual changes. It does not currently provide semantic screen context to the language model.

### 2.2 Voice-driven execution

```text
USER VOICE
     |
     v
Microphone Capture (sounddevice)
     |
     v
Energy-Based VAD (RMS)
     |
     v
Utterance Buffer
     |
     v
Minimum Duration Filter
     |
     v
Local Transcription (whisper.cpp)
     |
     v
Transcript Validation
     |
     v
Versioned Intent State
     |
     v
Local LLM Interpretation (Ollama)
     |
     v
Action Parser and Validation
     |
     v
Human Approval
     |
     v
Guarded Action Executor
     |
     v
macOS Application / URL
     |
     v
Visual Change Verification
```

### 2.3 Interruption and replacement

The voice-driven execution path supports cancellation and replacement of instructions.

A new usable instruction updates the versioned intent state. This invalidates outdated plans, prevents their remaining actions from starting, and triggers replanning when appropriate.

Replacement plans must pass validation and receive fresh human approval before execution.

**Architecture boundary:** Screen perception and voice-driven instruction execution are currently separate. Visual change detection does not yet provide semantic UI understanding or grounded visual information to the LLM.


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
- `app/execution/voice_interruption_demo.py`

Microphone audio is captured using `sounddevice`, with audio represented as chunks.

The capture implementation uses a bounded asynchronous queue. When the queue is full, incoming audio chunks can be dropped to prevent an ever-growing backlog.

Voice activity detection currently uses audio RMS energy:

- Detect speech activity using an energy threshold.
- Track the beginning of an utterance.
- Accumulate speech and silence chunks.
- Finalize an utterance after the configured silence duration.
- Apply pre-roll and maximum-buffer limits.

In the integrated voice interruption demonstration, completed utterances are subject to a minimum duration filter before being sent for transcription.

Utterances shorter than **1.25 seconds** are rejected. This helps avoid sending very short audio segments, which may produce unreliable or irrelevant transcription results.

**Current limitations:** This is basic energy-based VAD, not a neural speech-activity model. Background noise and quiet speech can affect detection. The duration threshold is a simple filtering rule and does not guarantee that an utterance contains valid speech.


### 3.3 Local Speech Transcription

**Files:**
- `app/intelligence/whisper_cpp_transcriber.py`
- `app/intelligence/transcription.py`
- `app/execution/voice_interruption_demo.py`

The prototype uses `whisper.cpp` with the local `base.en` model to transcribe recorded utterances.

The transcription pipeline:

1. Receives completed audio samples.
2. Converts them into a temporary WAV file.
3. Runs the local Whisper executable.
4. Returns the transcription as a final transcript.
5. Removes the temporary audio file.

No paid transcription API is required.

### Transcript validation

In the integrated voice interruption demonstration, transcription results are validated before they can update the current intent.

The validation logic:

- Rejects empty transcription results.
- Rejects the `[blank_audio]` marker.
- Rejects common non-speech descriptions, such as `(clapping)`, `(whistles)`, and `(dramatic music)`.
- Rejects text consisting entirely of short parenthesized descriptions.

Only transcripts that pass this validation proceed to cancellation-command detection or instruction replacement.

This is a lightweight filtering mechanism, not a comprehensive speech-confidence classifier. It can reject some legitimate parenthesized speech and does not guarantee that every accepted transcript is accurate.

**Current limitations:** Transcription is performed on completed utterances rather than streaming partial audio. Recognition quality and latency depend on audio quality, model warm-up, and hardware resources.



### 3.4 Intent State and Interruption Handling

**Files:**
- `app/intelligence/intent_state.py`
- `app/intelligence/intent_engine.py`
- `app/execution/replacement_orchestrator.py`

The intent state maintains a version number for the current instruction.

When a new usable instruction or cancellation updates the state, the version increments. An inference result is accepted only if it still belongs to the current version.

The intent engine checks whether its request is current before and after model inference. This prevents a delayed response to an older instruction from being treated as the latest plan.

The replacement orchestrator coordinates incoming instruction events and execution. When a newer instruction supersedes the current plan:

1. The current intent version is updated.
2. The previous action plan becomes stale.
3. The executor stops before starting another action from that plan.
4. The replacement orchestrator receives the new instruction event.
5. The intent engine generates a new plan.
6. The new plan is validated and presented for explicit approval.
7. The orchestrator checks that the replacement is still current before execution.

This mechanism is important because model inference can take longer than the time between user instructions.

**Important distinction:** Versioning prevents outdated inference results and remaining actions from controlling execution. It does not guarantee that an operating-system action already started can be cancelled or rolled back.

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
- `app/execution/voice_interruption_demo.py`

The executor supports two execution modes:

- **Dry run:** Display the actions that would be executed without performing them.
- **Approved execution:** Execute supported actions only after explicit user approval.

The current implementation uses macOS commands to open an allowlisted browser application and open a Google search URL.

Currently supported actions:

- `open_application`: Opens Google Chrome, Safari, or Firefox.
- `search`: Opens a Google search in Google Chrome.

Before execution, the executor prepares and validates action sequences:

- A search action already opens Google Chrome, so a redundant Chrome-launch action is removed.
- A plan combining a search with a conflicting browser launch, such as Safari, is rejected.
- Unsupported or conflicting combinations are not silently reordered.

The asynchronous executor checks whether the plan is still current before each action. If a newer instruction supersedes the plan, execution stops before the next action.

For replacement instructions, the orchestrator generates a new action plan and requests fresh human approval. A replacement plan is not automatically executed merely because it was generated successfully.

An action already launched by the operating system may still finish. The prototype cannot guarantee cancellation or rollback of an action that has already started.


### 3.7 Visual Action Verification

**File:** `app/perception/action_verifier.py`

The verifier captures a baseline screenshot before execution and compares subsequent frames against it.

It reports whether a significant visual change was detected, along with a change score and elapsed observation time.

This provides basic visual feedback after an action and can indicate that the screen changed during the observation period.

**Important limitation:** A visual change does not prove that the requested task succeeded. The verifier does not currently interpret page content, identify UI elements, or establish whether the intended application state was reached. Semantic verification would require understanding the resulting UI state or page content.



## 4. Voice-Triggered Cancellation and Instruction Replacement

**Files:**
- `app/execution/voice_interruption_demo.py`
- `app/execution/replacement_orchestrator.py`
- `app/intelligence/intent_state.py`
- `app/intelligence/intent_engine.py`
- `app/execution/action_executor.py`

The integrated voice demonstration supports cancellation and replacement instructions while an approved action plan is executing.

### 4.1 Audio Processing and Transcript Validation

The microphone listener continues capturing audio during execution.

1. VAD identifies a completed utterance.
2. The utterance duration filter rejects audio shorter than 1.25 seconds.
3. A background worker transcribes the audio using local whisper.cpp.
4. Transcript validation rejects empty outputs and common non-speech descriptions.
5. Only usable transcripts proceed to cancellation-command detection or instruction replacement.

### 4.2 Cancellation

The cancellation flow is:

1. The user approves an initial action plan.
2. The microphone listener continues capturing audio during execution.
3. A usable transcript is checked for a cancellation command.
4. Recognized cancellation phrases, including "stop", "cancel", "abort", and "nevermind", update the intent state.
5. The intent version increments, invalidating the current plan.
6. The executor checks the version before its next action and stops if the plan is outdated.

### 4.3 Replacement Instructions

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

### 4.4 Execution Boundary

Intent versioning prevents stale actions from starting after a newer instruction is accepted. However, an action already running in an operating-system subprocess may finish. The prototype does not guarantee rollback or termination of an action already underway.

A live demonstration successfully replaced an initial browser-search instruction with a new search instruction. The old plan was invalidated, the replacement was interpreted, approval was requested again, and the replacement plan executed.

**Current limitations:** Speech recognition can misinterpret instructions. VAD thresholds may affect utterance detection. Bounded queues can drop audio when overloaded. Transcript validation is a lightweight filter rather than a speech-confidence model. Replacement latency has not been established as a guaranteed real-time metric.



## 5. Concurrency and Latency Considerations

The system uses asynchronous tasks and bounded queues to keep input processing responsive.

Key design decisions include:

- Keep screen capture and microphone capture independent.
- Use a latest-frame mailbox rather than queueing every screen frame.
- Use bounded audio queues to limit backlog.
- Use RMS-based VAD to identify completed utterances.
- Reject very short utterances before transcription.
- Run blocking transcription and action operations outside the main asynchronous event loop.
- Discard outdated LLM responses using intent versions.
- Check plan validity immediately before each action.
- Require fresh human approval before executing replacement plans.

### Latest-frame-wins processing

Screen capture can produce frames faster than downstream processing can consume them. A one-slot mailbox ensures that consumers receive the latest available frame instead of processing an increasingly stale backlog.

This prioritizes freshness over processing every captured frame.

### Latency considerations

The prototype has component-level measurements and controlled pipeline experiments, but it has not established a comprehensive end-to-end latency benchmark.

The real-screen sequential-versus-concurrent experiment used simulated processing delay rather than actual LLM inference. It demonstrates improved capture throughput and stale-frame skipping, not faster inference or guaranteed sub-second task completion.

Individual transcription, capture, and verification timings should not be interpreted as complete agent response times.


## 6. Safety and Scope

Current safeguards include:

- Explicit user approval before execution.
- Dry-run support.
- Allowlisted application names.
- Restricted action types.
- Search query validation.
- Maximum action count and input validation.
- Transcript filtering before intent updates.
- Intent version checks before execution steps.
- Rejection of outdated model responses.
- Stopping execution when the plan becomes stale.
- Fresh approval before executing replacement plans.

### Current scope boundaries

The current prototype supports a limited set of macOS browser-launch and Google-search operations.

It does not yet provide:

- Arbitrary desktop control.
- General keyboard and mouse interaction.
- Semantic UI grounding or OCR-based element identification.
- Reliable coordinate-based interaction.
- Semantic task-success verification.
- Guaranteed rollback or termination of already-started actions.

Human approval and action validation reduce the risk of unintended execution, but they do not make arbitrary desktop automation safe. The executor therefore remains deliberately restricted.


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

1. Add semantic screen understanding using OCR and vision models.
2. Integrate grounded visual context into voice-driven instruction planning.
3. Add safe mouse and keyboard interaction with explicit action boundaries.
4. Verify task completion using UI state rather than pixel changes alone.
5. Improve VAD and handling of overlapping or noisy speech.
6. Add streaming partial transcription and confidence-aware transcript validation.
7. Add queue-overflow metrics and more robust interruption tests.
8. Improve cancellation and recovery for actions already underway.
9. Benchmark end-to-end latency, model inference time, transcription time, and interruption response time.
10. Compare the asynchronous architecture against a sequential screenshot–inference–action baseline using actual model inference.



## 9. Summary

SkyDive demonstrates a local-first architecture for voice-driven computer interaction, combining:

- Concurrent screen and microphone capture.
- Latest-frame-wins screen processing.
- RMS-based voice activity detection and utterance filtering.
- Local speech transcription and transcript validation.
- Versioned intent processing and stale inference rejection.
- Structured action planning and validation.
- Human-approved, guarded desktop execution.
- Voice-triggered cancellation and instruction replacement.
- Basic pixel-level visual change verification.

Its central design principle is that a new usable instruction must be able to invalidate an older plan before that plan continues executing.

The current prototype demonstrates interruptible, human-supervised browser automation. Screen perception remains separate from semantic instruction planning, desktop actions are limited, and end-to-end sub-second responsiveness has not been established.
