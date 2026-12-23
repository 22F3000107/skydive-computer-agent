# SkyDive – Real-Time Computer Use Agent

A Python prototype exploring concurrent screen perception, microphone input, model inference and safe desktop actions.

## Stage 1: local capture smoke test

### Requirements
- macOS
- Python 3.11 or 3.12 recommended
- Screen Recording and Microphone permissions for the terminal app

### Setup

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Run

```bash
python -m app.main
```

The smoke test captures the primary display and microphone concurrently for approximately eight seconds. It does not transmit audio or screen data, call an AI model, or control the mouse/keyboard.

### macOS permissions
Open System Settings → Privacy & Security → Screen & System Audio Recording (or Screen Recording, depending on macOS version) and Microphone. Enable access for Terminal or the terminal application you use, then fully quit and reopen it.

## Current architecture
- Screen capture: `mss`, initially 5 FPS.
- Audio capture: `sounddevice`, 0.5-second chunks.
- Frame mailbox: single-slot latest-frame-wins.
- Audio queue: bounded; oldest chunk is discarded under overload.
- No model provider selected yet; inference is intentionally deferred.

## Safety
This stage is observe-only. No desktop actions are executed.

## Stage 2: Intelligent screen observation

Run the observer for a 12-second verification session:

```bash
python -m app.perception.observe_demo
```

It captures at 5 FPS, downsamples frames for inexpensive OpenCV change detection,
and publishes changed frames into a single-slot latest-frame mailbox. Tune
`change_threshold` after testing with real desktop activity; the default is a
starting point, not a universal optimum.

Run unit tests:

```bash
python -m unittest tests.test_change_detector -v
```

## Stage 3 — Voice activity and intent state

Run the automated tests:

```bash
python -m unittest discover -s tests -v
```

Run the live microphone VAD demo (speak, pause, then speak again):

```bash
python -m app.audio.voice_demo
```

The VAD uses a simple RMS energy threshold (`0.015`) and three quiet 250 ms
chunks to close an utterance. Microphone noise varies, so the threshold may
need tuning. This is a baseline, not a robust neural VAD. The transcription
interface is provider-independent but intentionally has no provider configured
yet. `IntentState` increments a version whenever a new instruction arrives;
workers can check `is_current(version)` before acting to reject superseded work.
