# SkyDive --- Interruptible, Voice-Driven Computer-Use Agent

**SkyDive** is a local-first prototype exploring a more responsive
approach to computer-use agents. It combines screen and audio capture
components, local speech recognition, LLM-based instruction
interpretation, and guarded desktop action execution.

Its central design goal is **interruptible execution**: when a user
gives a newer instruction, the system can invalidate an older action
plan, stop its remaining actions, interpret the replacement instruction,
and request approval before executing the new plan.

The project focuses on three engineering challenges:

-   Processing incoming information without building up unnecessary
    backlogs.
-   Preventing outdated instructions from continuing to control
    execution.
-   Keeping desktop actions bounded, validated, and subject to human
    approval.


## Key Features

- **Concurrent input capture:** Independent screen and microphone capture components.
- **Latest-frame-wins processing:** Uses a one-slot mailbox to avoid accumulating outdated screen frames.
- **Visual change detection:** Uses OpenCV and downsampled grayscale frames to detect screen changes.
- **Voice activity detection:** Uses RMS-based audio analysis to identify speech segments.
- **Utterance duration filtering:** Rejects audio segments shorter than 1.25 seconds before transcription.
- **Local speech recognition:** Uses whisper.cpp to transcribe completed utterances.
- **Transcript validation:** Rejects empty transcription outputs and common non-speech descriptions before updating the current intent.
- **Local instruction interpretation:** Uses Ollama with Qwen 2.5 1.5B to produce structured action plans.
- **Versioned intent state:** New instructions invalidate previously generated plans.
- **Voice cancellation:** A user can cancel an executing task using a spoken cancellation instruction.
- **Instruction replacement:** A new spoken instruction can supersede the current plan and trigger replanning.
- **Human-in-the-loop execution:** Proposed actions require explicit approval.
- **Stale-action protection:** The executor checks whether a plan is still current before starting each action.
- **Visual change verification:** Checks whether the screen changes after an action.



## Architecture

The prototype has separate perception components and an integrated voice-driven execution demonstration.

```text
SCREEN PERCEPTION
────────────────────────────────────────

Screen Capture (mss)
        |
        v
Change Detection (OpenCV)
        |
        v
Latest-Frame Mailbox


VOICE-DRIVEN EXECUTION
────────────────────────────────────────

Microphone Capture (sounddevice)
        |
        v
Voice Activity Detection (RMS)
        |
        v
Utterance Duration Filter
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
Instruction Interpretation
(Ollama + Qwen 2.5 1.5B)
        |
        v
Structured Action Validation
        |
        v
Human Approval
        |
        v
Guarded Action Execution
        |
        v
Visual Change Verification
```

The integrated voice demonstration supports cancellation and replacement of instructions while an approved plan is executing.

**Architecture boundary:** Screen capture and visual change detection currently operate separately from voice-driven instruction interpretation. The prototype does not yet provide semantic screen understanding or pass grounded UI elements to the language model.

For implementation details, design decisions, and execution boundaries, see [ARCHITECTURE.md](ARCHITECTURE.md).


## Technology Stack

  Component                Technology
  ------------------------ ----------------------
  Language                 Python
  Screen capture           mss
  Image processing         OpenCV, NumPy
  Audio capture            sounddevice
  Audio processing         NumPy, soundfile
  Speech recognition       whisper.cpp
  Local LLM runtime        Ollama
  Planning model           Qwen 2.5 1.5B
  Asynchronous execution   asyncio
  Desktop actions          macOS `open` command
  Testing                  Python `unittest`

## Requirements

The current prototype targets macOS.

-   macOS
-   Python 3.12 recommended
-   Homebrew
-   Microphone and Screen Recording permissions
-   Ollama
-   whisper.cpp
-   Local Whisper model file

**Development environment:** Apple M1 MacBook Air with 8 GB RAM.

The project uses local models and does not require a paid model API key.

## Installation

### 1. Clone the repository

``` bash
git clone https://github.com/22F3000107/skydive-computer-agent.git
cd skydive-computer-agent
```

### 2. Create and activate a virtual environment

``` bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Python dependencies

``` bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Install Ollama and whisper.cpp

``` bash
brew install ollama whisper-cpp
```

Verify the installations:

``` bash
ollama --version
whisper-cli --help
```

### 5. Download the local LLM

Start the Ollama service in a separate terminal:

``` bash
ollama serve
```

In another terminal, activate the project virtual environment and pull
the model:

``` bash
ollama pull qwen2.5:1.5b
```

Confirm that the model is available:

``` bash
ollama list
```

The application uses the local Ollama endpoint:

``` text
http://localhost:11434
```

Default model:

``` text
qwen2.5:1.5b
```

### 6. Download the Whisper speech model

The transcriber expects the following file:

``` text
models/whisper/ggml-base.en.bin
```

Create the directory:

``` bash
mkdir -p models/whisper
```

Download the English base model:

``` bash
curl -L \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin \
  -o models/whisper/ggml-base.en.bin
```

Verify that the file exists:

``` bash
ls -lh models/whisper/ggml-base.en.bin
```

The model is intentionally excluded from Git because it is a large
binary file.


### 6b. Start the persistent Whisper server

Start the Whisper server in a separate terminal before running the live
voice demos. The server listens on `127.0.0.1:8080`.

```bash
whisper-server \
  -m models/whisper/ggml-base.en.bin \
  --host 127.0.0.1 \
  --port 8080 \
  -t 4
```

Keep this server running while using `voice_interruption_demo.py` or
`live_voice_intent_demo.py`.

Using the persistent server avoids reloading the Whisper model for
each utterance. In measured warm runs, median transcription time
was 0.268 seconds, compared with 1.004 seconds for the warmed CLI.



### 7. Grant macOS permissions

Open **System Settings → Privacy & Security**.

Grant the terminal application or IDE:

-   Microphone access
-   Screen Recording access

Restart the terminal or IDE after changing permissions if capture does
not work.

## Running the Project

Run commands from the repository root with the virtual environment
activated.

### Basic capture smoke test

``` bash
python -m app.main
```

Checks the core capture pipeline. This is not the full voice-driven
execution demonstration.

### Screen observation demo

``` bash
python -m app.perception.observe_demo
```

Demonstrates screen capture, frame comparison, and latest-frame
processing.

### Audio and voice activity demo

``` bash
python -m app.audio.voice_demo
```

Demonstrates microphone capture and voice activity detection.

### Action approval demo

``` bash
python -m app.execution.approval_demo
```

Demonstrates structured action planning, approval, and guarded
execution.

### Live interruption demo

``` bash
python -m app.execution.live_interruption_demo
```

Demonstrates interruption of an executing action sequence.

### Voice cancellation and instruction replacement demo

This is the main integrated demonstration.

``` bash
python -m app.execution.voice_interruption_demo
```

The demonstration:

1.  Creates an initial instruction.
2.  Uses Ollama to interpret it into a structured action plan.
3.  Displays the proposed actions and requests approval.
4.  Starts microphone listening and action execution.
5.  Transcribes a new spoken instruction locally.
6.  Invalidates the previous intent and stops its remaining actions.
7.  Generates a replacement plan when a new instruction is received.
8.  Requests approval for the replacement plan.
9.  Executes the approved replacement plan.

You can speak a cancellation instruction, for example:

> Cancel the current task.

Or provide a replacement instruction:

> Actually, search for computer-use AI agents.

**Demo note:** The integrated demonstration uses a deliberately slow
demonstration executor that waits before each action. This creates a
practical window to speak an interruption or replacement instruction. It
is a demonstration mechanism, not a measurement of normal action
latency.

## Supported Actions and Safety

The action parser supports a deliberately narrow set of actions.

  Action               Supported behavior
  -------------------- ------------------------------------------
  `open_application`   Opens Google Chrome, Safari, or Firefox.
  `search`             Opens a Google search in Google Chrome.

The executor uses macOS application and URL-opening commands.

When a search action is included, a redundant Google Chrome launch is
removed because the search action already opens Chrome. A plan combining
a search with a conflicting browser launch, such as Safari, is rejected.

The prototype does not yet provide general mouse movement, keyboard
input, or arbitrary desktop interaction.

### Safety measures

-   Structured action parsing and validation.
-   Allowlist of supported action types and applications.
-   Maximum action count and search-query length.
-   Explicit human approval before execution.
-   Intent-version checks before each action.
-   Rejection of outdated plans.
-   Rejection of conflicting browser and search actions.
-   No automatic execution of arbitrary model-generated commands.

An action already in progress cannot necessarily be rolled back. A newer
instruction prevents subsequent stale actions from starting; it does not
undo an action that has already completed.


## Tests

Run the complete test suite:

```bash
python -m unittest discover -s tests -v
```

Run a syntax compilation check:

```bash
python -m compileall -q app benchmarks tests
```

Check patch formatting:

```bash
git diff --check
```

The latest verified development test run passed **33 tests**.

The test suite covers:

- Screen capture and frame-change detection.
- Voice activity detection.
- Transcript validation and cancellation commands.
- Structured action parsing and validation.
- Execution approval.
- Intent interruption and stale-plan rejection.
- Stopping execution between actions.
- Replacement instruction orchestration.

Rerun the test suite before final submission to verify the current repository state.


## Benchmarks

Measured observations and experimental comparisons are documented in [BENCHMARKS.md](BENCHMARKS.md).

The benchmark document distinguishes between:

- Directly measured component timings.
- Single-run observations.
- Synthetic pipeline comparisons.
- Real-screen capture experiments.
- Integrated demonstration observations.

### Real-screen sequential-versus-concurrent experiment

A controlled experiment compared sequential and concurrent frame processing using a real screen-capture source, three trials, a 10-second capture window, and a simulated 500 ms processing delay.

| Measurement | Sequential | Concurrent |
|---|---:|---:|
| Median capture rate | 1.70 FPS | 9.90 FPS |
| Median processing rate | 1.70 FPS | 1.97 FPS |
| Intermediate frames skipped | 0 | 78 |

The concurrent implementation captured approximately 5.8 times as many frames during the configured capture window.

This demonstrates the benefit of independent capture and latest-frame-wins processing: the capture component continues observing the screen while the consumer processes frames without building up a backlog.

**Important qualifications:**

- Processing throughput remained around 2 FPS.
- The experiment used simulated processing delay, not actual LLM inference.
- It does not establish faster model inference or sub-second end-to-end task completion.
- The results are specific to the tested hardware and configuration.

The separate synthetic pipeline experiment and component-level measurements are also documented in [BENCHMARKS.md](BENCHMARKS.md).


## Current Limitations

SkyDive is a working prototype, not a general-purpose autonomous desktop agent.

- **No semantic screen understanding:** Screen observation currently uses pixel-level change detection rather than OCR, UI element recognition, or visual reasoning.
- **Separate perception and execution:** Screen observation is not yet semantically integrated into voice-driven instruction planning.
- **Basic voice activity detection:** RMS thresholds are used instead of a neural VAD model.
- **Completed-utterance transcription:** Speech recognition operates on completed utterances; streaming partial transcription is not implemented.
- **Basic transcript filtering:** Empty outputs and common non-speech descriptions are rejected, but robust speech-confidence classification is not implemented.
- **Limited desktop actions:** The executor supports launching allowlisted browsers and opening Google searches, not general mouse and keyboard interaction.
- **Limited visual verification:** Pixel changes are detected, but they do not establish whether the intended task succeeded.
- **Cancellation boundaries:** An action already underway cannot always be interrupted or rolled back. New instructions prevent subsequent stale actions from starting.
- **Latency not established:** End-to-end sub-second responsiveness has not been demonstrated.
- **Benchmark limitations:** The real-screen capture experiment uses simulated processing delay rather than actual LLM inference. The synthetic pipeline experiment is also not a complete real-world agent benchmark.


## Future Improvements

- Semantic screen understanding using OCR and vision models.
- Integration of grounded visual context into instruction planning.
- General keyboard and mouse interaction with stronger safety controls.
- Streaming speech recognition and improved voice activity detection.
- Confidence-aware transcript validation.
- More robust action cancellation, recovery, and interruption handling.
- Semantic task-success verification.
- Broader, reproducible end-to-end latency benchmarks.
- Sequential-versus-concurrent comparisons using identical workloads and actual model inference.


## Repository Structure

``` text
skydive-computer-agent/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── audio/
│   │   ├── audio_capture.py
│   │   ├── live_voice_intent_demo.py
│   │   ├── vad.py
│   │   └── voice_demo.py
│   ├── core/
│   │   └── latest_frame.py
│   ├── execution/
│   │   ├── action_executor.py
│   │   ├── approval_demo.py
│   │   ├── live_interruption_demo.py
│   │   ├── replacement_orchestrator.py
│   │   └── voice_interruption_demo.py
│   ├── intelligence/
│   │   ├── action_parser.py
│   │   ├── intent_engine.py
│   │   ├── intent_state.py
│   │   ├── ollama_client.py
│   │   ├── transcription.py
│   │   └── whisper_cpp_transcriber.py
│   └── perception/
│       ├── action_verifier.py
│       ├── change_detector.py
│       ├── observe_demo.py
│       ├── screen_capture.py
│       ├── screen_observer.py
│       └── verification_demo.py
├── benchmarks/
│   ├── benchmark_capture_stages.py
│   ├── benchmark_capture_stages_bgra.py
│   ├── benchmark_real_screen.py
│   ├── benchmark_real_concurrent_pipeline.py
│   ├── benchmark_whisper_server.py
│   ├── compare_frame_pipelines.py
│   └── latest_frame_results.json
├── tests/
│   ├── __init__.py
│   ├── test_change_detector.py
│   ├── test_executor.py
│   ├── test_executor_interruption.py
│   ├── test_intelligence.py
│   ├── test_intent_interruption.py
│   ├── test_replacement_orchestrator.py
│   ├── test_transcript_validation.py
│   └── test_vad.py
├── models/
│   └── whisper/             # Local model; not committed
├── ARCHITECTURE.md
├── BENCHMARKS.md
├── README.md
└── requirements.txt
```

## Author

**Deepak Kumar**

B.S. Data Science and Applications --- IIT Madras

-   GitHub: [22F3000107](https://github.com/22F3000107)
-   Portfolio:
    [deepakkumar.github.io](https://22f3000107.github.io/deepakkumar.github.io)
