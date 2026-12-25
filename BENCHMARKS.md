# Benchmarks and Evaluation

This document records component-level observations, functional demonstrations, automated test results, and controlled synthetic and real-screen pipeline experiments for SkyDive.

Results are preliminary and machine-specific. They should not be interpreted as a guarantee of real-time responsiveness or end-to-end task completion.

The evaluation covers:

- Frame-change detection, including RGB/BGRA handling.
- Local speech transcription.
- Visual change verification.
- Voice-triggered cancellation and instruction replacement.
- Intent supersession and stale-action protection.
- Automated unit tests.
- Synthetic sequential-versus-concurrent pipeline comparison.
- Real macOS screen-capture sequential-versus-concurrent comparison.
- RGB versus BGRA screen-capture optimization.


## 1. Evaluation Environment

  Component            Configuration
  -------------------- -----------------
  Device               MacBook Air
  Processor            Apple M1
  Unified Memory       8 GB
  Architecture         ARM64
  Operating System     macOS
  Python               3.12.10
  LLM Runtime          Ollama 0.40.25
  LLM                  Qwen 2.5 1.5B
  Speech Recognition   whisper.cpp
  Speech Model         Whisper base.en
  Screen Resolution    1920 × 1080

All measurements were collected locally on the above machine. Results
may vary with system load, model warm-up, screen activity, and input
conditions.

## 2. Screen Capture and Change Detection

The screen observer captures frames and uses downsampling, grayscale
conversion, and frame-difference analysis to identify significant visual
changes.

  Measurement                                      Observed Result
  ------------------------------------- --------------------------
  Screen resolution                                    1920 × 1080
  Static observer test duration           Approximately 12 seconds
  Frames captured in static test                                59
  Changed frames in static test                                  1
  Approximate capture rate                                4.92 FPS
  Frames captured in interactive test                           59
  Changed frames in interactive test                            17
  Last observed change score                                 7.372
  Frame publication time                                  0.278 ms

The frame publication measurement represents the time observed for
publishing a frame to the latest-frame mailbox. It is not the complete
screen-capture or perception latency.

## 3. Speech Recognition

Speech recognition is performed locally using whisper.cpp and the Whisper base.en model.

### 3.1 Initial CLI observations

| Measurement | Observed Result |
|---|---:|
| First transcription test | 22.178 seconds |
| Subsequent warmed CLI transcription test | 1.004 seconds |

The first run includes model loading and initialization overhead. The subsequent result is one warmed-run observation, not a guaranteed transcription latency.

### 3.2 Persistent Whisper server benchmark

A persistent whisper.cpp server was evaluated using the same recorded audio input across five consecutive transcription runs.

**Evaluation configuration:**
- Device: MacBook Air, Apple M1, 8 GB unified memory
- Model: Whisper base.en
- Runtime: whisper.cpp persistent server
- Server address: `127.0.0.1:8080`
- Threads: 4
- Input: `recordings/voice_test.wav`
- Trials: 5

| Measurement | Observed Result |
|---|---:|
| Run 1 | 0.325 seconds |
| Run 2 | 0.248 seconds |
| Run 3 | 0.278 seconds |
| Run 4 | 0.249 seconds |
| Run 5 | 0.268 seconds |
| Average | **0.274 seconds** |
| Median | **0.268 seconds** |
| Minimum | 0.248 seconds |
| Maximum | 0.325 seconds |

These measurements cover the transcription request using an already-running local server. They exclude microphone capture, voice activity detection, LLM planning, approval, action execution, and visual verification.

The benchmark can be reproduced by starting the Whisper server and running:

```bash
whisper-server \
  -m models/whisper/ggml-base.en.bin \
  --host 127.0.0.1 \
  --port 8080 \
  -t 4
```

In a separate terminal:

```bash
PYTHONPATH=. python benchmarks/benchmark_whisper_server.py
```

The benchmark implementation is `benchmarks/benchmark_whisper_server.py`.

A live voice test successfully transcribed an instruction to open Google Chrome and search for a Python tutorial.

Speech recognition is currently performed on completed utterances rather than continuously streaming partial transcripts.


## 4. Visual Verification

After an approved action, the prototype captures another screenshot and
checks whether a significant visual change occurred.

  Test                                        Observed Result
  ----------------------------------------- -----------------
  Standalone verification test                    2,137.06 ms
  Integrated verification test                      161.17 ms
  Subsequent integrated verification test           271.54 ms

These are individual observations from different test conditions. The
verification loop polls for a screen change, so the elapsed time depends
on when the change occurs and when the next observation is made.

**Important:** Detecting a visual change does not establish that the
requested task was completed correctly. The current verifier does not
semantically understand the screen.

## 5. Voice Interruption and Instruction Replacement

This section records two functional demonstrations: spoken cancellation
of an active plan and spoken replacement of an active instruction.

### 5.1 Voice-triggered cancellation

A live test evaluated whether a spoken cancellation command could
invalidate an existing execution plan.

Test scenario:

1.  The agent generated a plan to open Google Chrome and search for
    Python tutorials.
2.  The user approved the plan.
3.  The microphone listener remained active during execution.
4.  The user spoke: "cancel the current task."
5.  Whisper transcribed the cancellation command.
6.  The intent version was incremented, marking the original plan as
    outdated.
7.  The first action completed, but the subsequent search action was
    stopped.

**Observed outcome:** Voice-triggered cancellation successfully
prevented the remaining action in the plan from executing.

Limitations observed during testing:

-   An initial utterance was incorrectly transcribed as "Thank you."
-   A later cancellation utterance was correctly recognized.
-   The bounded transcription queue dropped an additional utterance when
    full.
-   An action already launched may complete; the prototype cannot undo
    it.

This demonstrates interruption handling, not guaranteed cancellation of
every action at any point in time.

### 5.2 Voice-triggered instruction replacement

The integrated replacement demonstration extends cancellation by
accepting a new spoken instruction while an approved plan is executing.

The demonstrated flow was:

1.  The agent interpreted an initial instruction and presented a
    proposed action plan.
2.  The user approved the initial plan.
3.  The microphone listener and action execution ran concurrently.
4.  The user spoke a replacement instruction.
5.  The local transcription worker produced the new instruction text.
6.  The intent state was updated, making the previous plan stale.
7.  The executor stopped the remaining actions from the outdated plan.
8.  The replacement orchestrator received the new instruction and
    requested a fresh interpretation from the local intent engine.
9.  The replacement plan was validated and presented for explicit
    approval.
10. After approval, the replacement plan was executed.

A successful demonstration used a replacement instruction to search for
computer-use AI agents. The replacement plan was presented for approval
before execution.

**Observed outcome:** The integrated demonstration completed the
cancellation, replanning, fresh-approval, and replacement-execution
flow.

**Measurement caveat:** This was a functional demonstration, not a
controlled latency benchmark. The demonstration executor deliberately
waits before actions to create a practical window for speaking an
interruption or replacement instruction. That wait must not be treated
as normal action latency or evidence of sub-second response.

## 6. Intent Supersession and Stale-Action Protection

The prototype uses versioned intent state.

-   Each new instruction increments the intent version.
-   Results from outdated model requests are discarded.
-   The executor checks whether the plan is still current before
    starting each action.
-   When a newer instruction arrives, remaining actions from the
    previous plan are stopped.
-   A replacement plan is validated and requires fresh user approval
    before execution.

Automated tests cover stale inference rejection, stopping execution
between actions, and replacement orchestration.

The live voice cancellation and replacement demonstrations additionally
exercise these behaviors with microphone input.

An action already launched by the operating system may still finish. The
prototype does not provide rollback for an action that has already
started.


## 7. Automated Tests

The project includes unit tests for:

- Frame-change detection, including RGB/BGRA handling.
- Voice activity detection and intent-state updates.
- Structured action parsing and validation.
- Dry-run execution and approval requirements.
- Action execution and browser/search action handling.
- Intent interruption and stale inference rejection.
- Stopping execution between actions.
- Replacement orchestration.
- Transcript validation, including empty outputs and common non-speech descriptions.

The latest verified full test run completed with **33 tests passed**. This is a development result; rerun the full suite before final submission to confirm the result for the final repository state.

Run the suite with:

```bash
python -m unittest discover -s tests -v
```


## 8. Controlled Synthetic Frame-Pipeline Comparison

A repeated controlled experiment compared a sequential frame-processing
pipeline with a concurrent latest-frame-wins pipeline.

### Experimental setup

  Parameter                                      Configuration
  ---------------------------- -------------------------------
  Trials                                                     5
  Capture window per trial                          10 seconds
  Target producer rate                                  30 FPS
  Simulated processing delay                  500 ms per frame
  Input                                       Synthetic frames
  Mailbox                        Single-slot latest-frame-wins

The sequential pipeline captures a frame and processes it before
capturing the next one. The concurrent pipeline captures independently
while a consumer processes the newest available frame. Intermediate
outdated frames are skipped.

### Aggregate results

  Measurement                    Sequential   Concurrent latest-frame
  ---------------------------- ------------ -------------------------
  Capture FPS (median)                 2.00                     30.00
  Capture FPS (range)            2.00--2.00              29.99--30.00
  Processing FPS (median)              2.00                      2.00
  Processing FPS (range)         2.00--2.00                1.98--2.00
  Frames captured per trial              20                       300
  Frames processed per trial             20                        21
  Frames skipped per trial                0                       279

### Frame-age observations

  Concurrent pipeline measurement     Median across trials               Range
  --------------------------------- ---------------------- -------------------
  Processing-start age P50                         5.08 ms      2.54--18.86 ms
  Processing-start age P95                        14.74 ms     8.24--103.05 ms
  Completion age P50                             505.73 ms   502.92--519.51 ms
  Completion age P95                             515.94 ms   509.35--604.04 ms

### Interpretation

The concurrent pipeline sustained approximately 30 FPS capture while
processing remained close to 2 FPS, consistent with the simulated 500 ms
processing time.

It captured approximately 15 times as many frames as the sequential
pipeline during the capture window. Rather than building a backlog, it
skipped intermediate frames and retained the latest available frame.

The processing throughput did not increase. The experiment demonstrates
independent capture and latest-frame freshness behavior, not faster
model inference or end-to-end task completion.

The processing-start age varied between trials, including a higher P95
observation of 103.05 ms. These variations are retained rather than
omitted.

**Limitations:** This experiment uses synthetic frames and a simulated
processing delay. It does not measure real screen-capture performance,
Whisper transcription, LLM inference, action execution, or end-to-end
instruction latency. It is not a full comparison against a traditional
sequential screenshot-to-model-to-action agent.

Raw measurements are saved in `benchmarks/latest_frame_results.json`.
The benchmark implementation is `benchmarks/compare_frame_pipelines.py`.


## 9. Evaluation Summary

The current implementation demonstrates:

- Concurrent screen and microphone capture.
- Latest-frame-wins processing to avoid accumulating stale screen frames.
- Local speech transcription using Whisper.cpp.
- Minimum utterance-duration filtering and basic transcript validation to reject empty outputs and obvious non-speech descriptions.
- Local instruction planning using Ollama and Qwen2.5 1.5B.
- Versioned intent state to reject stale inference results.
- Voice-triggered cancellation and instruction replacement.
- Explicit human approval before supported actions execute.
- Basic pixel-change verification after execution.
- Synthetic and real-screen experiments showing the difference between sequential and concurrent capture pipelines.

These results demonstrate working components and controlled pipeline behavior, not a fully autonomous desktop agent with proven sub-second end-to-end response time.


## 10. Future Benchmarking Work

Further evaluation should measure:

-   End-to-end instruction-to-action latency.
-   Repeated warmed-up speech-recognition latency.
-   LLM inference latency through the actual application client.
-   Screen observation rate under different workloads.
-   Voice interruption recognition and cancellation latency.
-   Voice replacement recognition and replanning latency.
-   Queue overflow and dropped-utterance rates.
-   Success rate across a fixed set of repeatable tasks.
-   Real screen-capture throughput under different workloads.
-   End-to-end comparison of sequential and concurrent AI-agent
    workflows using identical tasks and inputs.

## 11. Real macOS Screen Capture: RGB vs BGRA Optimization

A capture-path optimization was evaluated on the MacBook Air M1. The
original RGB path converted every captured frame to RGB and copied the
full-resolution image before change detection.

The optimized observer captures BGRA frames, performs change detection
directly on BGRA input, and converts to RGB only when a changed frame
needs to be published to the latest-frame mailbox.

### Single-run comparison

Both measurements used a 20 FPS target and a 20-second capture window.

  Measurement                          Original RGB   Optimized BGRA
  ---------------------------------- -------------- ----------------
  Elapsed time                              20.04 s          20.03 s
  Frames captured                               355              380
  Actual capture rate                     17.72 FPS        18.97 FPS
  Changed frames published                       84              113
  Unchanged frames filtered                     271              267
  mss.grab() P50                          39.117 ms        39.457 ms
  mss.grab() P95                          55.819 ms        49.237 ms
  Frame conversion/acquisition P50        11.468 ms         0.195 ms
  Change detection P50                     1.486 ms         1.559 ms
  Mailbox publication P50                  0.154 ms         0.138 ms

For the RGB pipeline, conversion includes channel reordering and a
full-resolution copy on every frame.

For the BGRA pipeline, array acquisition does not perform that RGB
conversion. BGRA-to-RGB conversion occurs only for changed frames.

The BGRA-to-RGB conversion P50 was 0.388 ms across the 113 changed
frames in the optimized run.

### Interpretation

The optimized implementation avoids unnecessary full-resolution RGB
conversion for unchanged frames. In the measured run, 267 of 380
captured frames did not require RGB conversion.

The observed throughput was 18.97 FPS for BGRA and 17.72 FPS for RGB.
This is a preliminary single-run comparison, not a controlled or
statistically significant throughput improvement. Screen activity and
system load were not identical between runs.

The measured `mss.grab()` P50 remained approximately 39 ms in both runs
and is the largest measured capture-stage cost.

### Optimized observer integration check

A separate 12-second observer test reported:

  Measurement                  Observed result
  -------------------------- -----------------
  Frames observed                           60
  Changed frames published                  15
  Observed capture rate               4.98 FPS
  Last publication time               0.936 ms
  Latest frame shape           1080 × 1920 × 3
  Latest mailbox version                    15

The three-channel output confirms that the optimized internal BGRA
capture path preserves RGB-compatible frames for downstream consumers.

### Automated validation


At the time of this optimization run, the full test suite passed 27 tests, including the BGRA-specific tests for RGB/BGRA equivalence, identical BGRA frame filtering, and modified BGRA frame detection. The current suite has since expanded to 33 tests (see Section 7).


### Limitations

These measurements cover screen capture, frame conversion, change
detection, and mailbox publication. They do not establish faster LLM
inference or lower end-to-end instruction-to-action latency.

The comparison uses one run per pipeline. Repeated controlled trials
with identical screen activity are needed before claiming a reliable
throughput improvement.

## 12. Real macOS Screen Capture: Sequential vs Concurrent Pipeline

A repeated experiment compared sequential processing with the concurrent
latest-frame-wins architecture using the actual macOS screen capture
implementation (`mss`).

### Experimental setup

| Parameter | Configuration |
|---|---:|
| Device | MacBook Air, Apple M1, 8 GB |
| Capture target | 10 FPS |
| Capture window | 10 seconds |
| Simulated processing delay | 500 ms per frame |
| Trials | 3 |
| Frame source | Actual macOS screen |
| Concurrent buffer | Single-slot latest-frame mailbox |

The sequential pipeline captures a frame and waits for processing to
finish before capturing another. The concurrent pipeline captures
independently while a consumer processes the newest available frame.

### Median results across three trials

| Measurement | Sequential | Concurrent latest-frame |
|---|---:|---:|
| Frames captured | 17 | 99 |
| Frames processed | 17 | 21 |
| Frames skipped | 0 | 78 |
| Capture FPS | 1.70 | 9.90 |
| Processing FPS | 1.70 | 1.97 |
| Completion age P50 | 501.48 ms | 509.01 ms |
| Completion age P95 | 501.96 ms | 525.96 ms |

### Interpretation

The concurrent pipeline sustained approximately 9.90 FPS capture,
compared with 1.70 FPS for the sequential pipeline under the same
configured processing delay. This is approximately 5.8 times the
sequential capture rate.


The sequential pipeline captured only after each simulated processing step completed. The concurrent pipeline continued capturing while processing was in progress. It skipped a median of 78 intermediate frames across the three trials in favor of newer frames.



Processing throughput remained close to 2 FPS in both modes, consistent
with the simulated 500 ms processing delay.

Completion-age P50 was approximately 509 ms for the concurrent pipeline
and 501 ms for the sequential pipeline. This indicates that the
latest-frame approach maintained fresh input without reducing the
simulated processing time.

### Limitations

This experiment uses real macOS screen capture but simulated processing.
It does not measure actual LLM inference, speech recognition, action
execution, or end-to-end instruction-to-action latency.

The concurrent trials took approximately 10.66 seconds to finish because
the consumer was allowed to complete its final pending frame after the
10-second capture window. Capture FPS is calculated over the configured
capture window.

These results demonstrate the capture and backpressure behavior of the
concurrent architecture. They do not establish sub-second end-to-end
agent responsiveness or faster model inference.
