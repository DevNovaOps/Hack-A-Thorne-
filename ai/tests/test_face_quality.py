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
        self.assertEqual(low['quality_tier'], 'UNUSABLE')
        self.assertTrue(any('Low face resolution' in i for i in low['issues']))

    def test_degraded_but_usable_passport_portrait_metrics(self):
        from ai.face_verification.quality import classify_quality_metrics

        # Typical scanned passport portrait: adequate size, slightly soft/bright/glare -> DEGRADED but usable
        passport_metrics = {
            'face_width': 110,
            'face_height': 142,
            'sharpness_laplacian': 28.5,
            'mean_brightness': 224.0,
            'overexposed_ratio': 0.24,
            'underexposed_ratio': 0.0,
            'yaw_ratio': 0.12,
        }
        res = classify_quality_metrics(passport_metrics)
        self.assertTrue(res['usable'])
        self.assertTrue(res['degraded'])
        self.assertEqual(res['quality_tier'], 'DEGRADED')
        self.assertEqual(res['overall_status'], 'DEGRADED')
        self.assertEqual(len(res['severe_issues']), 0)
        self.assertGreater(len(res['soft_issues']), 0)

        # Slightly small but usable passport portrait (40x52 px)
        small_usable = classify_quality_metrics({'face_width': 40, 'face_height': 52, 'sharpness_laplacian': 60.0, 'mean_brightness': 130.0})
        self.assertTrue(small_usable['usable'])
        self.assertEqual(small_usable['quality_tier'], 'DEGRADED')

        # Moderate different lighting (slightly dark: mean_brightness=38) remains usable
        dim_usable = classify_quality_metrics({'face_width': 120, 'face_height': 140, 'sharpness_laplacian': 80.0, 'mean_brightness': 38.0, 'underexposed_ratio': 0.30})
        self.assertTrue(dim_usable['usable'])
        self.assertEqual(dim_usable['quality_tier'], 'DEGRADED')

    def test_extreme_yaw_and_overexposure_flagged(self):
        bright = np.full((240, 240, 3), 248, dtype=np.uint8)
        res = assess_face_quality(bright, {'bbox': [20, 20, 200, 200], 'landmarks': [[60, 90], [120, 90], [135, 110], [70, 150], [120, 150]]})
        self.assertFalse(res['usable'])
        self.assertTrue(any('Overexposed' in i for i in res['issues']))
        self.assertTrue(any('yaw' in i.lower() for i in res['issues']))


if __name__ == '__main__':
    unittest.main()
