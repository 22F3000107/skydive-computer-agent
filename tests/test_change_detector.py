import unittest
import cv2
import numpy as np

from app.perception.change_detector import FrameChangeDetector


class TestFrameChangeDetector(unittest.TestCase):
    def test_first_frame_is_change(self):
        detector = FrameChangeDetector()
        changed, score = detector.compare(
            np.zeros((100, 100, 3), dtype=np.uint8)
        )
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
        detector.compare(
            np.zeros((100, 100, 3), dtype=np.uint8)
        )
        changed, score = detector.compare(
            np.full((100, 100, 3), 255, dtype=np.uint8)
        )
        self.assertTrue(changed)
        self.assertGreater(score, 3.0)

    def test_bgra_frame_matches_rgb_frame(self):
        rgb = np.zeros((100, 200, 3), dtype=np.uint8)
        rgb[20:60, 30:90] = (255, 100, 50)
        bgra = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGRA)

        rgb_detector = FrameChangeDetector()
        bgra_detector = FrameChangeDetector()

        rgb_result = rgb_detector.compare(rgb)
        bgra_result = bgra_detector.compare(bgra)

        self.assertEqual(rgb_result[0], bgra_result[0])
        self.assertAlmostEqual(rgb_result[1], bgra_result[1], places=3)

    def test_identical_bgra_frame_is_not_change(self):
        detector = FrameChangeDetector()
        frame = np.zeros((100, 100, 4), dtype=np.uint8)
        detector.compare(frame)

        changed, score = detector.compare(frame.copy())

        self.assertFalse(changed)
        self.assertEqual(score, 0.0)

    def test_modified_bgra_frame_is_detected(self):
        detector = FrameChangeDetector(threshold=3.0)
        original = np.zeros((100, 100, 4), dtype=np.uint8)
        modified = original.copy()
        modified[:, :, :3] = 255

        detector.compare(original)
        changed, score = detector.compare(modified)

        self.assertTrue(changed)
        self.assertGreater(score, 3.0)


if __name__ == "__main__":
    unittest.main()
