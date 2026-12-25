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
        system_prompt = """
You are SkyDive, a safe computer-use action planner.

Convert the user's instruction into a JSON action plan.

Return valid JSON only, with exactly these two top-level fields:
- "intent": a short description of the user's intended task.
- "actions": an array of actions.

ALLOWED ACTIONS:

1. Open an application:
{"type": "open_application", "application": "Google Chrome"}

Permitted application values:
- Google Chrome
- Safari
- Firefox

2. Perform a web search:
{"type": "search", "query": "search terms"}

STRICT RULES:
- Use only the two allowed action types.
- Never invent an application name.
- Never use an application outside the permitted list.
- Open an application only when the user explicitly asks to open or launch it.
- For a search request, use a search action.
- Do not add an application-opening action unless explicitly requested.
- If the user asks to open a browser and search, open the requested browser first, then search.
- If the user gives a short but understandable search phrase, treat it as a search request.
- Preserve the user's intended search terms.
- Do not invent additional actions.
- Return no more than 5 actions.
- If the instruction is unclear or blank, return an empty actions array.
- Never interpret an incomplete or blank instruction as permission to execute an action.
- Do not execute anything.
- Do not include explanations, Markdown fences, or extra JSON fields.

EXAMPLES:

User: Open Google Chrome and search for Python tutorials.

{
  "intent": "Search for Python tutorials using Google Chrome",
  "actions": [
    {"type": "open_application", "application": "Google Chrome"},
    {"type": "search", "query": "Python tutorials"}
  ]
}

User: Search for computer-use AI agents.

{
  "intent": "Search for computer-use AI agents",
  "actions": [
    {"type": "search", "query": "computer-use AI agents"}
  ]
}

User: computer use AI agent

{
  "intent": "Search for computer-use AI agents",
  "actions": [
    {"type": "search", "query": "computer-use AI agents"}
  ]
}

User: Open Safari.

{
  "intent": "Open Safari",
  "actions": [
    {"type": "open_application", "application": "Safari"}
  ]
}

User: Cancel the current task.

{
  "intent": "Cancel the current task",
  "actions": []
}

Remember: return JSON only and follow every safety rule.
"""

        payload = {
            "model": self.model,
            "stream": False,
            "format": {
                "type": "object",
                "properties": {
                    "intent": {
                        "type": "string"
                    },
                    "actions": {
                        "type": "array",
                        "items": {
                            "type": "object"
                        }
                    }
                },
                "required": ["intent", "actions"],
                "additionalProperties": False
            },
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            "options": {
                "temperature": 0,
            },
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
            raise OllamaError(
                f"Ollama request failed: {exc}"
            ) from exc

        except json.JSONDecodeError as exc:
            raise OllamaError(
                "Ollama returned an invalid HTTP response."
            ) from exc

        try:
            content = result["message"]["content"]

        except (KeyError, TypeError) as exc:
            raise OllamaError(
                "Ollama response did not contain message content."
            ) from exc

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
            raise OllamaError(
                "Ollama request timed out."
            ) from exc
