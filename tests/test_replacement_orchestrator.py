
import asyncio
import time
import unittest

from app.execution.action_executor import ActionExecutor, ExecutionResult
from app.execution.replacement_orchestrator import (
    InstructionEvent,
    run_replacement_loop,
)
from app.intelligence.intent_engine import IntentEngine
from app.intelligence.intent_state import IntentState


class MockOllamaClient:
    async def generate(self, prompt):
        if "computer-use ai agents" in prompt.lower():
            return """
            {
                "intent": "Search computer-use AI agents",
                "actions": [
                    {"type": "search", "query": "computer-use AI agents"}
                ]
            }
            """

        return """
        {
            "intent": "Search Python tutorials",
            "actions": [
                {"type": "search", "query": "Python tutorials"}
            ]
        }
        """


class TestReplacementOrchestrator(unittest.IsolatedAsyncioTestCase):

    async def test_new_instruction_replaces_old_plan(self):
        state = IntentState()
        engine = IntentEngine(MockOllamaClient(), state)

        initial_intent = await state.update(
            "Search for Python tutorials"
        )
        initial_result = await engine.interpret(initial_intent)

        self.assertIsNotNone(initial_result)

        instruction_queue = asyncio.Queue()
        executed = []

        executor = ActionExecutor(dry_run=True)

        def fake_execute(action):
            executed.append(action.value)

            # Simulate an action already in progress.
            time.sleep(0.08)

            return ExecutionResult(True, f"Executed {action.value}")

        executor._execute_action = fake_execute

        async def approve(result):
            return True

        async def send_replacement():
            await asyncio.sleep(0.02)

            new_intent = await state.update(
                "Actually search for computer-use AI agents"
            )

            await instruction_queue.put(
                InstructionEvent(intent=new_intent)
            )

        replacement_task = asyncio.create_task(send_replacement())

        results = await run_replacement_loop(
            initial_result=initial_result,
            instruction_queue=instruction_queue,
            state=state,
            engine=engine,
            executor=executor,
            approve=approve,
        )

        await replacement_task

        self.assertEqual(
            executed,
            ["Python tutorials", "computer-use AI agents"],
        )

        self.assertTrue(state.is_current(state.current.version))
        self.assertGreaterEqual(len(results), 2)

class TestInvalidReplacementPlan(unittest.IsolatedAsyncioTestCase):

    async def test_invalid_replacement_does_not_crash_or_execute(self):
        class InvalidReplacementClient:
            async def generate(self, prompt):
                return '{"unexpected": "invalid response"}'

        state = IntentState()
        engine = IntentEngine(InvalidReplacementClient(), state)

        initial_intent = await state.update("Search Python tutorials")

        # A valid initial plan is needed to start the orchestrator.
        from app.intelligence.action_parser import parse_action_plan
        from app.intelligence.intent_engine import InterpretedIntent

        initial_result = InterpretedIntent(
            version=initial_intent.version,
            plan=parse_action_plan("""
            {
                "intent": "Search Python tutorials",
                "actions": [
                    {"type": "search", "query": "Python tutorials"}
                ]
            }
            """),
        )

        instruction_queue = asyncio.Queue()
        executor = ActionExecutor(dry_run=True)

        executed = []

        def fake_execute(action):
            executed.append(action.value)

            # Keep execution in progress so the replacement arrives during execution.
            time.sleep(0.08)

            return ExecutionResult(True, f"Executed {action.value}")

        executor._execute_action = fake_execute

        async def approve(result):
            return True

        async def send_invalid_replacement():
            await asyncio.sleep(0.02)
            new_intent = await state.update("Search computer-use AI agents")
            await instruction_queue.put(InstructionEvent(intent=new_intent))

            # Send cancellation after the invalid replacement is rejected.
            await asyncio.sleep(0.20)
            cancel_intent = await state.update("Cancel")
            await instruction_queue.put(
                InstructionEvent(intent=cancel_intent, cancellation=True)
            )

        sender = asyncio.create_task(send_invalid_replacement())

        results = await run_replacement_loop(
            initial_result=initial_result,
            instruction_queue=instruction_queue,
            state=state,
            engine=engine,
            executor=executor,
            approve=approve,
        )

        await sender

        self.assertEqual(executed, ["Python tutorials"])
        self.assertEqual(len(results), 1)

if __name__ == "__main__":
    unittest.main()
