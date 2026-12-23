"""Interactive execution with approval and stale-intent protection."""
import asyncio

from app.intelligence.intent_state import IntentState
from app.intelligence.ollama_client import OllamaClient
from app.intelligence.intent_engine import IntentEngine
from app.execution.action_executor import ActionExecutor
from app.perception.action_verifier import (
    capture_one_frame,
    verify_screen_change,
)


async def main():
    state = IntentState()
    engine = IntentEngine(OllamaClient(), state)

    intent = await state.update(
        "Open Google Chrome and search for Python tutorials"
    )

    result = await engine.interpret(intent)

    if result is None:
        print("Instruction became outdated. Aborting.")
        return

    print("\nProposed actions:")
    for index, action in enumerate(result.plan.actions, 1):
        print(f"{index}. {action.type}: {action.value}")

    approval = input("\nApprove these actions? Type YES to continue: ")

    if approval.strip() != "YES":
        print("Execution cancelled.")
        return

    if not state.is_current(result.version):
        print("Instruction became outdated. Execution cancelled.")
        return

    print("\nCapturing screen before execution...")
    try:
        before = await capture_one_frame()
        print(f"Baseline captured: {before.shape}")
    except Exception as exc:
        print(f"Could not capture baseline: {exc}")
        print("Aborting execution.")
        return

    executor = ActionExecutor(dry_run=False)

    print("\nExecuting approved actions...")
    outcomes = await executor.execute_async(
        result.plan,
        approved=True,
        is_current=lambda: state.is_current(result.version),
    )

    for outcome in outcomes:
        status = "SUCCESS" if outcome.success else "STOPPED/FAILED"
        print(f"[{status}] {outcome.message}")

    if not any(outcome.success for outcome in outcomes):
        print("\nNo action succeeded. Skipping visual verification.")
        return

    print("\nChecking screen for visual feedback...")
    verification = await verify_screen_change(
        before,
        timeout_seconds=5,
        fps=2,
        threshold=3.0,
    )

    print("\nVisual verification:")
    print(f"Changed: {verification.changed}")
    print(f"Change score: {verification.change_score:.3f}")
    print(f"Elapsed: {verification.elapsed_ms:.2f} ms")
    print(verification.message)


if __name__ == "__main__":
    asyncio.run(main())
