import asyncio
import time
import soundfile as sf
import statistics

from app.intelligence.whisper_cpp_transcriber import WhisperCppTranscriber


async def main():
    audio, sample_rate = sf.read(
        "recordings/voice_test.wav",
        dtype="float32",
    )

    transcriber = WhisperCppTranscriber(
        server_url="http://127.0.0.1:8080",
        timeout_seconds=30,
    )

    times = []

    for i in range(5):
        start = time.perf_counter()
        result = await transcriber.transcribe(audio, sample_rate)
        elapsed = time.perf_counter() - start
        times.append(elapsed)

        print(f"Run {i + 1}: {elapsed:.3f}s | {result.text}")

    print(f"\nAverage: {statistics.mean(times):.3f}s")
    print(f"Median:  {statistics.median(times):.3f}s")
    print(f"Min:     {min(times):.3f}s")
    print(f"Max:     {max(times):.3f}s")


asyncio.run(main())
