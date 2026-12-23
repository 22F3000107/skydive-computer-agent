"""Lightweight RMS-based voice activity detection for streaming audio chunks."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class VADResult:
    is_speech: bool
    rms: float
    started: bool = False
    ended: bool = False

class VoiceActivityDetector:
    """Classify chunks using RMS energy and a short silence hangover.

    This is a practical baseline, not a noise-robust production VAD. Tune
    threshold for the microphone and environment.
    """
    def __init__(self, threshold: float = 0.015, silence_chunks_to_end: int = 3,
                 min_speech_chunks: int = 2):
        if threshold <= 0 or silence_chunks_to_end < 1 or min_speech_chunks < 1:
            raise ValueError("VAD settings must be positive")
        self.threshold = threshold
        self.silence_chunks_to_end = silence_chunks_to_end
        self.min_speech_chunks = min_speech_chunks
        self.in_speech = False
        self._speech_chunks = 0
        self._silence_chunks = 0

    def process(self, samples: np.ndarray) -> VADResult:
        audio = np.asarray(samples, dtype=np.float32)
        rms = float(np.sqrt(np.mean(np.square(audio))) if audio.size else 0.0)
        speech_now = rms >= self.threshold
        started = ended = False
        if speech_now:
            self._speech_chunks += 1
            self._silence_chunks = 0
            if not self.in_speech and self._speech_chunks >= self.min_speech_chunks:
                self.in_speech = True
                started = True
        else:
            self._silence_chunks += 1
            if self.in_speech and self._silence_chunks >= self.silence_chunks_to_end:
                self.in_speech = False
                self._speech_chunks = 0
                self._silence_chunks = 0
                ended = True
            elif not self.in_speech:
                self._speech_chunks = 0
        return VADResult(is_speech=self.in_speech, rms=rms, started=started, ended=ended)
