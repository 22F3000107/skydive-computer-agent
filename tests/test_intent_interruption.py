import asyncio
import unittest

from app.intelligence.intent_state import IntentState
from app.intelligence.intent_engine import IntentEngine


class SlowMockClient:
    async def generate(self, prompt):
        await asyncio.sleep(0.3)
        return """
        {
            "intent": "search",
            "actions": [
                {"type": "search", "value": "Python tutorials"}
            ]
        }
        """


class TestIntentInterruption(unittest.IsolatedAsyncioTestCase):
    async def test_new_instruction_discards_old_model_result(self):
        state = IntentState()
        engine = IntentEngine(SlowMockClient(), state)

        old_intent = await state.update(
            "Search for Python tutorials"
        )

        old_task = asyncio.create_task(
            engine.interpret(old_intent)
        )

        # Simulate a user interrupting while inference is running.
        await asyncio.sleep(0.05)

        new_intent = await state.update(
            "Actually search for machine learning tutorials"
        )

        old_result = await old_task

        self.assertIsNone(old_result)
        self.assertTrue(state.is_current(new_intent.version))
        self.assertEqual(
            state.current.text,
            "Actually search for machine learning tutorials",
        )


if __name__ == "__main__":
    unittest.main()
