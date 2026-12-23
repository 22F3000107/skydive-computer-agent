"""Parse and validate action plans returned by the language model."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re


ALLOWED_APPLICATIONS = {
    "Google Chrome",
    "Safari",
    "Firefox",
}

MAX_ACTIONS = 5
MAX_QUERY_LENGTH = 200


class ActionParseError(ValueError):
    """Raised when an action plan is malformed or unsafe."""


@dataclass(frozen=True)
class ProposedAction:
    type: str
    value: str


@dataclass(frozen=True)
class ActionPlan:
    intent: str
    actions: tuple[ProposedAction, ...]


def _remove_markdown_fence(content: str) -> str:
    content = content.strip()

    match = re.fullmatch(
        r"```(?:json)?\s*(.*?)\s*```",
        content,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if match:
        return match.group(1).strip()

    return content


def parse_action_plan(content: str) -> ActionPlan:
    if not isinstance(content, str) or not content.strip():
        raise ActionParseError("Model response is empty.")

    cleaned = _remove_markdown_fence(content)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ActionParseError("Model response is not valid JSON.") from exc

    if not isinstance(data, dict):
        raise ActionParseError("Action plan must be a JSON object.")

    if set(data.keys()) != {"intent", "actions"}:
        raise ActionParseError(
            "Action plan must contain exactly 'intent' and 'actions'."
        )

    intent = data["intent"]
    actions = data["actions"]

    if not isinstance(intent, str) or not intent.strip():
        raise ActionParseError("Intent must be a non-empty string.")

    if len(intent) > 500:
        raise ActionParseError("Intent is too long.")

    if not isinstance(actions, list):
        raise ActionParseError("Actions must be a list.")

    if len(actions) > MAX_ACTIONS:
        raise ActionParseError("Too many actions in one plan.")

    validated = []

    for item in actions:
        if not isinstance(item, dict):
            raise ActionParseError("Each action must be a JSON object.")

        action_type = item.get("type")

        if action_type == "open_application":
            if set(item.keys()) != {"type", "application"}:
                raise ActionParseError("Invalid open_application fields.")

            application = item["application"]

            if not isinstance(application, str) or application not in ALLOWED_APPLICATIONS:
                raise ActionParseError("Application is not allowed.")

            validated.append(
                ProposedAction(type=action_type, value=application)
            )

        elif action_type == "search":
            if set(item.keys()) != {"type", "query"}:
                raise ActionParseError("Invalid search fields.")

            query = item["query"]

            if not isinstance(query, str) or not query.strip():
                raise ActionParseError("Search query must not be empty.")

            if len(query) > MAX_QUERY_LENGTH:
                raise ActionParseError("Search query is too long.")

            validated.append(
                ProposedAction(type=action_type, value=query.strip())
            )

        else:
            raise ActionParseError("Unsupported action type.")

    return ActionPlan(
        intent=intent.strip(),
        actions=tuple(validated),
    )
