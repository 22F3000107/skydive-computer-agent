import unittest

from app.intelligence.action_parser import (
    ActionParseError,
    parse_action_plan,
)


class TestActionParser(unittest.TestCase):

    def test_valid_json(self):
        response = """
        {
            "intent": "Search for Python tutorials",
            "actions": [
                {"type": "open_application", "application": "Google Chrome"},
                {"type": "search", "query": "Python tutorials"}
            ]
        }
        """
        plan = parse_action_plan(response)

        self.assertEqual(len(plan.actions), 2)
        self.assertEqual(plan.actions[0].value, "Google Chrome")
        self.assertEqual(plan.actions[1].value, "Python tutorials")

    def test_markdown_fenced_json(self):
        response = '''```json
        {
            "intent": "Search",
            "actions": [{"type": "search", "query": "Python"}]
        }
        ```'''

        plan = parse_action_plan(response)
        self.assertEqual(plan.actions[0].value, "Python")

    def test_invalid_json(self):
        with self.assertRaises(ActionParseError):
            parse_action_plan("{invalid json}")

    def test_unsupported_action(self):
        response = {
            "intent": "Do something",
            "actions": [{"type": "delete_files", "path": "/"}],
        }

        import json
        with self.assertRaises(ActionParseError):
            parse_action_plan(json.dumps(response))

    def test_unapproved_application(self):
        response = {
            "intent": "Open an application",
            "actions": [
                {"type": "open_application", "application": "Terminal"}
            ],
        }

        import json
        with self.assertRaises(ActionParseError):
            parse_action_plan(json.dumps(response))

    def test_empty_search_query(self):
        response = {
            "intent": "Search",
            "actions": [{"type": "search", "query": "   "}],
        }

        import json
        with self.assertRaises(ActionParseError):
            parse_action_plan(json.dumps(response))

    def test_unexpected_top_level_field(self):
        response = {
            "intent": "Search",
            "actions": [],
            "execute_now": True,
        }

        import json
        with self.assertRaises(ActionParseError):
            parse_action_plan(json.dumps(response))


if __name__ == "__main__":
    unittest.main()
