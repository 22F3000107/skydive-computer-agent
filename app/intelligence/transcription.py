"""Provider-independent speech-to-text contract; concrete provider comes later."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol
import numpy as np

@dataclass(frozen=True)
class Transcript:
    text: str
    is_final: bool
    confidence: float | None = None

class Transcriber(Protocol):
    async def transcribe(self, audio: np.ndarray, sample_rate: int) -> Transcript:
        """Return a partial or final transcript for one audio segment."""
        ...

class NotConfiguredTranscriber:
    async def transcribe(self, audio: np.ndarray, sample_rate: int) -> Transcript:
        raise RuntimeError(
            "No speech-to-text provider configured yet. Stage 3 validates audio/VAD; "
            "provider integration is a later step."
        )
