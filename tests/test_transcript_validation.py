
import unittest

from app.execution.voice_interruption_demo import (
    is_usable_transcript,
    is_cancellation_command,
)


class TestTranscriptValidation(unittest.TestCase):

    def test_accepts_normal_instruction(self):
        self.assertTrue(
            is_usable_transcript("Search for AI agents")
        )

    def test_accepts_cancellation_command(self):
        self.assertTrue(
            is_usable_transcript("Stop the current task")
        )
        self.assertTrue(
            is_cancellation_command("Stop the current task")
        )

    def test_rejects_empty_transcript(self):
        self.assertFalse(is_usable_transcript(""))

    def test_rejects_blank_audio_marker(self):
        self.assertFalse(is_usable_transcript("[BLANK_AUDIO]"))

    def test_rejects_parenthesized_sound_descriptions(self):
        sounds = [
            "(clapping)",
            "(whistles)",
            "(air whooshing)",
            "(dramatic music)",
            "(knocking)",
        ]

        for sound in sounds:
            with self.subTest(sound=sound):
                self.assertFalse(is_usable_transcript(sound))


if __name__ == "__main__":
    unittest.main()
