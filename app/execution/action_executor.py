"""Safely execute approved actions with optional stale-intent protection."""
from __future__ import annotations

import asyncio
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote_plus

from app.intelligence.action_parser import ActionPlan, ProposedAction


@dataclass(frozen=True)
class ExecutionResult:
    success: bool
    message: str


class ActionExecutor:
    def __init__(self, dry_run: bool = True):
        self.dry_run = dry_run

    def _prepare_actions(
        self,
        plan: ActionPlan,
    ) -> tuple[list[ProposedAction], str | None]:
        """Avoid redundant Chrome launches and reject browser conflicts."""
        has_search = any(
            action.type == "search" for action in plan.actions
        )

        if not has_search:
            return list(plan.actions), None

        applications = [
            action.value
            for action in plan.actions
            if action.type == "open_application"
        ]

        if any(app != "Google Chrome" for app in applications):
            return [], (
                "Conflicting browser actions: search currently uses "
                "Google Chrome. Choose Chrome or remove the search action."
            )

        # Search itself opens Google Chrome with the requested URL.
        actions = [
            action
            for action in plan.actions
            if not (
                action.type == "open_application"
                and action.value == "Google Chrome"
            )
        ]

        return actions, None

    def execute(
        self,
        plan: ActionPlan,
        approved: bool = False,
    ) -> list[ExecutionResult]:
        """Synchronous execution retained for existing callers."""
        if not approved:
            return [
                ExecutionResult(
                    False,
                    "Execution requires explicit user approval.",
                )
            ]

        actions, error = self._prepare_actions(plan)

        if error:
            return [ExecutionResult(False, error)]

        results = []

        for action in actions:
            result = self._execute_action(action)
            results.append(result)

            if not result.success:
                break

        return results

    async def _before_action(self, action: ProposedAction) -> None:
        """Asynchronous hook before an action starts."""
        return None

    async def execute_async(
        self,
        plan: ActionPlan,
        approved: bool,
        is_current: Callable[[], bool],
    ) -> list[ExecutionResult]:
        """Execute actions without blocking the event loop.

        Check intent freshness before and after the pre-action hook.
        An action already launched cannot necessarily be undone.
        """
        if not approved:
            return [
                ExecutionResult(
                    False,
                    "Execution requires explicit user approval.",
                )
            ]

        actions, error = self._prepare_actions(plan)

        if error:
            return [ExecutionResult(False, error)]

        results = []

        for action in actions:
            if not is_current():
                results.append(
                    ExecutionResult(
                        False,
                        "Execution stopped: instruction became outdated.",
                    )
                )
                break

            await self._before_action(action)

            # A replacement may arrive while the pre-action hook is running.
            if not is_current():
                results.append(
                    ExecutionResult(
                        False,
                        "Execution stopped: instruction became outdated.",
                    )
                )
                break

            result = await asyncio.to_thread(
                self._execute_action,
                action,
            )
            results.append(result)

            if not result.success:
                break

        return results

    def _execute_action(self, action: ProposedAction) -> ExecutionResult:
        if action.type == "open_application":
            return self._open_application(action.value)

        if action.type == "search":
            return self._search(action.value)

        return ExecutionResult(False, "Unsupported action rejected.")

    def _open_application(self, application: str) -> ExecutionResult:
        allowed = {"Google Chrome", "Safari", "Firefox"}

        if application not in allowed:
            return ExecutionResult(False, "Application not allowed.")

        if self.dry_run:
            return ExecutionResult(
                True,
                f"[DRY RUN] Would open {application}.",
            )

        try:
            subprocess.run(
                ["open", "-a", application],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
            return ExecutionResult(True, f"Opened {application}.")
        except (subprocess.SubprocessError, OSError) as exc:
            return ExecutionResult(
                False,
                f"Could not open application: {exc}",
            )

    def _search(self, query: str) -> ExecutionResult:
        if not isinstance(query, str) or not query.strip():
            return ExecutionResult(False, "Empty search query rejected.")

        url = "https://www.google.com/search?q=" + quote_plus(query)

        if self.dry_run:
            return ExecutionResult(
                True,
                f"[DRY RUN] Would open search: {url}",
            )

        try:
            subprocess.run(
                ["open", "-a", "Google Chrome", url],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
            return ExecutionResult(True, f"Opened search for: {query}")
        except (subprocess.SubprocessError, OSError) as exc:
            return ExecutionResult(
                False,
                f"Could not perform search: {exc}",
            )
