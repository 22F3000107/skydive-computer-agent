"""Interactive test for post-action screen verification."""
import asyncio

from app.perception.action_verifier import (
    capture_one_frame,
    verify_screen_change,
)


async def main():
    print("Capturing baseline screen...")
    before = await capture_one_frame()
    print(f"Baseline captured: {before.shape}")

    input("\nNow change something visible on your screen, then press ENTER...")

    print("\nChecking for visual changes...")
    result = await verify_screen_change(
        before,
        timeout_seconds=5,
        fps=2,
        threshold=3.0,
    )

    print("\nVerification result:")
    print(f"Changed: {result.changed}")
    print(f"Change score: {result.change_score:.3f}")
    print(f"Elapsed: {result.elapsed_ms:.2f} ms")
    print(result.message)


if __name__ == "__main__":
    asyncio.run(main())
