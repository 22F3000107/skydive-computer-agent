"""Local speech-to-text provider using whisper.cpp."""
from __future__ import annotations

import asyncio
import shutil
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from app.intelligence.transcription import Transcript


class WhisperCppTranscriber:
    def __init__(
        self,
        model_path: str = "models/whisper/ggml-base.en.bin",
        executable: str = "whisper-cli",
        threads: int = 4,
        timeout_seconds: float = 30.0,
    ):
        self.model_path = Path(model_path).expanduser().resolve()
        self.executable = shutil.which(executable) or executable
        self.threads = threads
        self.timeout_seconds = timeout_seconds

        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"Whisper model not found: {self.model_path}"
            )

    async def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int,
    ) -> Transcript:
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")

        samples = np.asarray(audio, dtype=np.float32)

        if samples.size == 0:
            return Transcript(text="", is_final=True)

        # Convert multi-channel input to mono.
        if samples.ndim == 2:
            if samples.shape[1] > 1:
                samples = samples.mean(axis=1)
            else:
                samples = samples[:, 0]

        samples = samples.reshape(-1)

        if not np.isfinite(samples).all():
            raise ValueError("Audio contains NaN or infinite values")

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
            audio_path = Path(temp.name)

        try:
            sf.write(str(audio_path), samples, sample_rate, subtype="PCM_16")

            process = await asyncio.create_subprocess_exec(
                self.executable,
                "-m", str(self.model_path),
                "-f", str(audio_path),
                "-l", "en",
                "-t", str(self.threads),
                "-np",
                "-nt",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=self.timeout_seconds,
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.communicate()
                raise TimeoutError(
                    f"Whisper exceeded {self.timeout_seconds} seconds"
                )

            if process.returncode != 0:
                error = stderr.decode("utf-8", errors="replace").strip()
                raise RuntimeError(
                    f"Whisper failed (exit {process.returncode}): {error}"
                )

            text = stdout.decode("utf-8", errors="replace").strip()

            return Transcript(
                text=text,
                is_final=True,
                confidence=None,
            )

        finally:
            audio_path.unlink(missing_ok=True)
