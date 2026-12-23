import unittest
import numpy as np

from app.perception.change_detector import FrameChangeDetector


class TestFrameChangeDetector(unittest.TestCase):
    def test_first_frame_is_change(self):
        detector = FrameChangeDetector()
        changed, score = detector.compare(np.zeros((100, 100, 3), dtype=np.uint8))
        self.assertTrue(changed)
        self.assertEqual(score, 255.0)

    def test_identical_frame_is_not_change(self):
        detector = FrameChangeDetector(threshold=3.0)
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        detector.compare(frame)
        changed, score = detector.compare(frame.copy())
        self.assertFalse(changed)
        self.assertEqual(score, 0.0)

    def test_large_change_is_detected(self):
        detector = FrameChangeDetector(threshold=3.0)
        detector.compare(np.zeros((100, 100, 3), dtype=np.uint8))
        changed, score = detector.compare(np.full((100, 100, 3), 255, dtype=np.uint8))
        self.assertTrue(changed)
        self.assertGreater(score, 3.0)


if __name__ == "__main__":
    unittest.main()
