import unittest

from app.execution.action_executor import ActionExecutor
from app.intelligence.action_parser import parse_action_plan


class TestActionExecutor(unittest.TestCase):

    def setUp(self):
        self.plan = parse_action_plan("""
        {
            "intent": "Search for Python tutorials",
            "actions": [
                {"type": "open_application", "application": "Google Chrome"},
                {"type": "search", "query": "Python tutorials"}
            ]
        }
        """)

    def test_requires_approval(self):
        executor = ActionExecutor(dry_run=True)
        results = executor.execute(self.plan, approved=False)

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].success)
        self.assertIn("approval", results[0].message.lower())

    def test_dry_run_does_not_execute(self):
        executor = ActionExecutor(dry_run=True)
        results = executor.execute(self.plan, approved=True)

        self.assertEqual(len(results), 2)
        self.assertTrue(all(result.success for result in results))
        self.assertIn("DRY RUN", results[0].message)
        self.assertIn("DRY RUN", results[1].message)


if __name__ == "__main__":
    unittest.main()
