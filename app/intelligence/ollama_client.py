"""Async client for a locally running Ollama instance."""
from __future__ import annotations

import asyncio
import json
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


class OllamaError(RuntimeError):
    """Raised when the local Ollama service fails."""


class OllamaClient:
    def __init__(
        self,
        model: str = "qwen2.5:1.5b",
        base_url: str = "http://localhost:11434",
        timeout: float = 30.0,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Convert the user's instruction into a JSON action plan. "
                        "Return an object with exactly these top-level fields: "
                        "'intent' (string) and 'actions' (array). "
                        "Allowed actions: "
                        "{'type':'open_application','application':'Google Chrome'} "
                        "or {'type':'search','query':'search terms'}. "
                        "Use only these action types. Do not execute anything. "
                        "Return JSON only."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0},
            "keep_alive": "5m",
        }

        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise OllamaError("Ollama returned an invalid HTTP response.") from exc

        try:
            content = result["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise OllamaError("Ollama response did not contain message content.") from exc

        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Ollama returned empty content.")

        return content

    async def generate(self, prompt: str) -> str:
        if not prompt or not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._request, prompt),
                timeout=self.timeout + 2,
            )
        except asyncio.TimeoutError as exc:
            raise OllamaError("Ollama request timed out.") from exc
