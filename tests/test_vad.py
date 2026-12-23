import unittest
import numpy as np
from app.audio.vad import VoiceActivityDetector

class TestVoiceActivityDetector(unittest.TestCase):
    def test_silence_is_not_speech(self):
        vad = VoiceActivityDetector(threshold=0.01)
        result = vad.process(np.zeros(4000, dtype=np.float32))
        self.assertFalse(result.is_speech)
        self.assertFalse(result.started)

    def test_speech_starts_after_minimum_chunks(self):
        vad = VoiceActivityDetector(threshold=0.01, min_speech_chunks=2)
        loud = np.full(4000, 0.1, dtype=np.float32)
        self.assertFalse(vad.process(loud).started)
        self.assertTrue(vad.process(loud).started)

    def test_speech_ends_after_silence_hangover(self):
        vad = VoiceActivityDetector(threshold=0.01, min_speech_chunks=1, silence_chunks_to_end=2)
        loud = np.full(4000, 0.1, dtype=np.float32)
        quiet = np.zeros(4000, dtype=np.float32)
        self.assertTrue(vad.process(loud).started)
        self.assertFalse(vad.process(quiet).ended)
        self.assertTrue(vad.process(quiet).ended)
        self.assertFalse(vad.in_speech)

class TestIntentState(unittest.IsolatedAsyncioTestCase):
    async def test_new_intent_supersedes_old(self):
        from app.intelligence.intent_state import IntentState
        state = IntentState()
        first = await state.update("open browser")
        second = await state.update("stop, open settings")
        self.assertEqual(first.version, 1)
        self.assertEqual(second.version, 2)
        self.assertFalse(state.is_current(first.version))
        self.assertTrue(state.is_current(second.version))

    async def test_wait_for_change(self):
        from app.intelligence.intent_state import IntentState
        state = IntentState()
        waiter = asyncio.create_task(state.wait_for_change(0))
        await state.update("scroll down")
        result = await asyncio.wait_for(waiter, timeout=1)
        self.assertEqual(result.text, "scroll down")

import asyncio
