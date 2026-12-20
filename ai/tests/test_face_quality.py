"""Unit tests for face quality checks: blur, exposure, low resolution, and yaw pose."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.face_verification.quality import assess_face_quality  # noqa: E402


class TestFaceQuality(unittest.TestCase):
    def test_no_face_reported_unusable(self):
        res = assess_face_quality(np.zeros((200, 200, 3), dtype=np.uint8), None)
        self.assertFalse(res['usable'])
        self.assertEqual(res['overall_status'], 'NO_FACE')

    def test_blurred_and_low_res_selfie_flagged(self):
        sharp = np.random.default_rng(1).integers(40, 200, size=(200, 200, 3), dtype=np.uint8)
        blur = cv2.GaussianBlur(sharp, (15, 15), 5.0)
        res = assess_face_quality(blur, {'bbox': [40, 40, 160, 160], 'landmarks': [[75, 90], [125, 90], [100, 115], [80, 135], [120, 135]]})
        self.assertFalse(res['usable'])
        self.assertTrue(any('Blurry' in i for i in res['issues']))

        low = assess_face_quality(sharp, {'bbox': [10, 10, 40, 40]})
        self.assertFalse(low['usable'])
        self.assertTrue(any('Low face resolution' in i for i in low['issues']))

    def test_extreme_yaw_and_overexposure_flagged(self):
        bright = np.full((240, 240, 3), 248, dtype=np.uint8)
        res = assess_face_quality(bright, {'bbox': [20, 20, 200, 200], 'landmarks': [[60, 90], [120, 90], [135, 110], [70, 150], [120, 150]]})
        self.assertFalse(res['usable'])
        self.assertTrue(any('Overexposed' in i for i in res['issues']))
        self.assertTrue(any('yaw' in i.lower() for i in res['issues']))


if __name__ == '__main__':
    unittest.main()
