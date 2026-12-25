"""Local speech-to-text provider using whisper.cpp CLI or persistent server."""
from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
import urllib.error
import urllib.request
import uuid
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
        server_url: str | None = None,
    ):
        self.model_path = Path(model_path).expanduser().resolve()
        self.executable = shutil.which(executable) or executable
        self.threads = threads
        self.timeout_seconds = timeout_seconds
        self.server_url = server_url.rstrip("/") if server_url else None

        # The model file is only needed for CLI mode.
        if not self.server_url and not self.model_path.is_file():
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

            if self.server_url:
                text = await asyncio.to_thread(
                    self._transcribe_server, audio_path
                )
            else:
                text = await self._transcribe_cli(audio_path)

            return Transcript(
                text=text,
                is_final=True,
                confidence=None,
            )

        finally:
            audio_path.unlink(missing_ok=True)

    def _transcribe_server(self, audio_path: Path) -> str:
        """Send a WAV file to an already-running whisper-server."""
        boundary = f"----SkyDiveBoundary{uuid.uuid4().hex}"

        body_parts = []

        def add_field(name: str, value: str) -> None:
            body_parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n".encode("utf-8")
            )

        add_field("temperature", "0.0")
        add_field("response_format", "json")

        audio_bytes = audio_path.read_bytes()
        body_parts.append(
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="audio.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n".encode("utf-8")
            + audio_bytes
            + b"\r\n"
        )

        body_parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(body_parts)

        request = urllib.request.Request(
            f"{self.server_url}/inference",
            data=body,
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout_seconds
            ) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Whisper server returned HTTP {exc.code}: {details}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Could not reach Whisper server at {self.server_url}: {exc}"
            ) from exc

        if not isinstance(result, dict) or "text" not in result:
            raise RuntimeError(
                f"Unexpected Whisper server response: {result!r}"
            )

        return str(result["text"]).strip()

    async def _transcribe_cli(self, audio_path: Path) -> str:
        """Use the original whisper-cli process-based implementation."""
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

        return stdout.decode("utf-8", errors="replace").strip()
