import unittest

from app.execution.action_executor import ActionExecutor, ExecutionResult
from app.intelligence.action_parser import parse_action_plan


class TestExecutorInterruption(unittest.IsolatedAsyncioTestCase):

    async def test_stale_plan_stops_before_next_action(self):
        plan = parse_action_plan("""
        {
            "intent": "Open Chrome and search Python tutorials",
            "actions": [
                {"type": "open_application", "application": "Google Chrome"},
                {"type": "search", "query": "Python tutorials"}
            ]
        }
        """)

        executor = ActionExecutor(dry_run=True)
        current = True
        executed = []

        def fake_execute(action):
            nonlocal current
            executed.append(action.type)

            # Simulate a new instruction arriving during action one.
            current = False

            return ExecutionResult(
                True,
                f"Simulated {action.type}",
            )

        executor._execute_action = fake_execute

        results = await executor.execute_async(
            plan,
            approved=True,
            is_current=lambda: current,
        )

        self.assertEqual(executed, ["open_application"])
        self.assertEqual(len(results), 2)
        self.assertIn("outdated", results[-1].message.lower())

    async def test_async_executor_requires_approval(self):
        plan = parse_action_plan("""
        {
            "intent": "Search Python",
            "actions": [
                {"type": "search", "query": "Python"}
            ]
        }
        """)

        executor = ActionExecutor(dry_run=True)

        results = await executor.execute_async(
            plan,
            approved=False,
            is_current=lambda: True,
        )

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].success)
        self.assertIn("approval", results[0].message.lower())


if __name__ == "__main__":
    unittest.main()
