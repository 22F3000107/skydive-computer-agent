
"""Coordinate safe replacement of an executing intent."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from collections.abc import Awaitable, Callable

from app.execution.action_executor import (
    ActionExecutor,
    ExecutionResult,
)
from app.intelligence.action_parser import ActionParseError
from app.intelligence.intent_engine import (
    IntentEngine,
    InterpretedIntent,
)
from app.intelligence.intent_state import Intent, IntentState


@dataclass(frozen=True)
class InstructionEvent:
    intent: Intent
    cancellation: bool = False


ApprovalCallback = Callable[
    [InterpretedIntent], Awaitable[bool]
]


async def run_replacement_loop(
    initial_result: InterpretedIntent,
    instruction_queue: asyncio.Queue,
    state: IntentState,
    engine: IntentEngine,
    executor: ActionExecutor,
    approve: ApprovalCallback,
) -> list[ExecutionResult]:
    """Execute plans sequentially, replacing stale plans safely."""

    all_results: list[ExecutionResult] = []
    current_result: InterpretedIntent | None = initial_result

    while True:
        if current_result is None:
            event = await instruction_queue.get()

            if event.cancellation:
                print("[INTERRUPT] Task cancelled.")
                return all_results

            try:
                current_result = await engine.interpret(event.intent)
            except ActionParseError as exc:
                print(f"[REPLAN] Invalid action plan rejected: {exc}")
                current_result = None
                continue

            if current_result is None:
                print("[REPLAN] Instruction was superseded.")
                continue

            if not await approve(current_result):
                print("[CANCELLED] Replacement was not approved.")
                return all_results

            if not state.is_current(current_result.version):
                print("[REPLAN] Replacement became outdated.")
                current_result = None
                continue

        execution_task = asyncio.create_task(
            executor.execute_async(
                current_result.plan,
                approved=True,
                is_current=lambda: state.is_current(
                    current_result.version
                ),
            )
        )

        event_task = asyncio.create_task(
            instruction_queue.get()
        )

        done, _ = await asyncio.wait(
            {execution_task, event_task},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if event_task in done:
            event = event_task.result()

            # Wait for the old action to finish before replanning.
            outcomes = await execution_task
            all_results.extend(outcomes)

            if event.cancellation:
                print("[INTERRUPT] Current task cancelled.")
                return all_results

            print(
                f"[REPLAN] New instruction received: "
                f"{event.intent.text}"
            )

            try:
                replacement = await engine.interpret(event.intent)
            except ActionParseError as exc:
                print(f"[REPLAN] Invalid action plan rejected: {exc}")
                current_result = None
                continue

            if replacement is None:
                print("[REPLAN] New instruction was superseded.")
                current_result = None
                continue

            if not await approve(replacement):
                print("[CANCELLED] Replacement was not approved.")
                return all_results

            if not state.is_current(replacement.version):
                print("[REPLAN] Replacement became outdated.")
                current_result = None
                continue

            current_result = replacement

        else:
            event_task.cancel()
            await asyncio.gather(
                event_task,
                return_exceptions=True,
            )

            outcomes = await execution_task
            all_results.extend(outcomes)

            print("[DONE] Execution finished.")
            return all_results
