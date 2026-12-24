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

    def test_combined_chrome_and_search_avoids_duplicate_launch(self):
        executor = ActionExecutor(dry_run=True)
        results = executor.execute(self.plan, approved=True)

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].success)
        self.assertIn("search", results[0].message.lower())
        self.assertIn("DRY RUN", results[0].message)

    def test_search_only(self):
        plan = parse_action_plan("""
        {
            "intent": "Search Python",
            "actions": [
                {"type": "search", "query": "Python"}
            ]
        }
        """)

        executor = ActionExecutor(dry_run=True)
        results = executor.execute(plan, approved=True)

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].success)

    def test_conflicting_browser_and_search_rejected(self):
        plan = parse_action_plan("""
        {
            "intent": "Open Safari and search Python",
            "actions": [
                {"type": "open_application", "application": "Safari"},
                {"type": "search", "query": "Python"}
            ]
        }
        """)

        executor = ActionExecutor(dry_run=True)
        results = executor.execute(plan, approved=True)

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].success)
        self.assertIn("conflicting browser", results[0].message.lower())


if __name__ == "__main__":
    unittest.main()
