"""Convert versioned user instructions into validated action proposals."""
from __future__ import annotations

from dataclasses import dataclass

from app.intelligence.action_parser import ActionPlan, parse_action_plan
from app.intelligence.intent_state import Intent, IntentState
from app.intelligence.ollama_client import OllamaClient


@dataclass(frozen=True)
class InterpretedIntent:
    version: int
    plan: ActionPlan


class IntentEngine:
    def __init__(self, client: OllamaClient, state: IntentState):
        self.client = client
        self.state = state

    async def interpret(
        self, intent: Intent
    ) -> InterpretedIntent | None:
        if not self.state.is_current(intent.version):
            return None

        raw_response = await self.client.generate(intent.text)

        # Discard results that became stale during model inference.
        if not self.state.is_current(intent.version):
            return None

        plan = parse_action_plan(raw_response)

        if not self.state.is_current(intent.version):
            return None

        return InterpretedIntent(
            version=intent.version,
            plan=plan,
        )
