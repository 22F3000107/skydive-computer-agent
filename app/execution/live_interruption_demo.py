
"""Demonstrate live terminal instructions superseding an executing plan."""

import asyncio
import sys
import time

from app.intelligence.intent_state import IntentState
from app.intelligence.ollama_client import OllamaClient
from app.intelligence.intent_engine import IntentEngine
from app.execution.action_executor import ActionExecutor


async def wait_for_new_instruction(state):
    """Wait for terminal input without blocking the execution event loop."""
    loop = asyncio.get_running_loop()
    future = loop.create_future()
    stdin_fd = sys.stdin.fileno()

    def on_input():
        if not future.done():
            future.set_result(sys.stdin.readline())

    loop.add_reader(stdin_fd, on_input)

    try:
        line = await future
        text = line.strip()

        if not text:
            return None

        return await state.update(text)
    finally:
        loop.remove_reader(stdin_fd)


async def main():
    state = IntentState()
    engine = IntentEngine(OllamaClient(), state)

    initial_text = "Open Google Chrome and search for Python tutorials"
    intent = await state.update(initial_text)

    print(f"Initial instruction: {initial_text}")
    print("Interpreting instruction...")

    result = await engine.interpret(intent)

    if result is None:
        print("Instruction became outdated. Aborting.")
        return

    print("\nProposed actions:")
    for index, action in enumerate(result.plan.actions, 1):
        print(f"{index}. {action.type}: {action.value}")

    approval = input("\nApprove these actions? Type YES: ")

    if approval.strip() != "YES":
        print("Execution cancelled.")
        return

    if not state.is_current(result.version):
        print("Instruction is outdated. Aborting.")
        return

    executor = SlowDemoExecutor(dry_run=False)

    print("\nExecution started.")
    print("While it is running, type a new instruction and press Enter.")
    print("Example: STOP")

    execution_task = asyncio.create_task(
        executor.execute_async(
            result.plan,
            approved=True,
            is_current=lambda: state.is_current(result.version),
        )
    )

    interrupt_task = asyncio.create_task(
        wait_for_new_instruction(state)
    )

    done, pending = await asyncio.wait(
        {execution_task, interrupt_task},
        return_when=asyncio.FIRST_COMPLETED,
    )

    if interrupt_task in done:
        new_intent = await interrupt_task

        if new_intent is not None:
            print(f"\n[INTERRUPT] New instruction received: {new_intent.text}")
            print(f"[INTERRUPT] Intent version is now {new_intent.version}.")
            print("[INTERRUPT] The old plan is now stale.")

        outcomes = await execution_task
    else:
        interrupt_task.cancel()
        await asyncio.gather(interrupt_task, return_exceptions=True)
        outcomes = await execution_task

    print("\nExecution results:")
    for outcome in outcomes:
        status = "SUCCESS" if outcome.success else "STOPPED/FAILED"
        print(f"[{status}] {outcome.message}")

    if state.is_current(result.version):
        print("\nOriginal plan completed or finished without interruption.")
    else:
        print("\nOriginal plan was superseded by a newer instruction.")

class SlowDemoExecutor(ActionExecutor):
    """Adds a delay so live interruption can be tested reliably."""

    def _execute_action(self, *args, **kwargs):
        time.sleep(4)
        return super()._execute_action(*args, **kwargs)


if __name__ == "__main__":
    asyncio.run(main())
