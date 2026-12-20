"""Unit tests for MiniFASNetV2 presentation-attack detection & strict static-upload honesty."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.face_verification.configuration import FaceEngineConfig  # noqa: E402
from ai.face_verification.liveness import MiniFASNetLivenessAssessor  # noqa: E402


class TestLiveness(unittest.TestCase):
    def test_static_upload_always_returns_liveness_not_verified(self):
        assessor = MiniFASNetLivenessAssessor()
        img = np.full((240, 240, 3), 180, dtype=np.uint8)
        out = assessor.assess(img, {'bbox': [40, 40, 180, 180]}, capture_source='upload')
        self.assertEqual(out['status'], 'LIVENESS_NOT_VERIFIED')
        self.assertEqual(
            out['explanation'],
            'Liveness not verified — a static image cannot establish physical presence.',
        )
        self.assertTrue(out['advisory_only'])
        self.assertFalse(out['validated_liveness'])
        self.assertIsNone(out['scores'])

    def test_missing_weights_for_camera_returns_unavailable(self):
        with tempfile.TemporaryDirectory() as td:
            assessor = MiniFASNetLivenessAssessor(FaceEngineConfig(liveness_path=Path(td) / 'missing.pth'))
            out = assessor.assess(np.zeros((240, 240, 3), dtype=np.uint8), {'bbox': [40, 40, 180, 180]}, capture_source='camera')
            self.assertEqual(out['status'], 'LIVENESS_UNAVAILABLE')

    def test_camera_frame_runs_real_minifasnet_v2(self):
        assessor = MiniFASNetLivenessAssessor()
        if not assessor.is_available():
            self.skipTest('MiniFASNetV2 weights unavailable locally.')
        rng = np.random.default_rng(12)
        img = rng.integers(30, 220, size=(320, 320, 3), dtype=np.uint8)
        out = assessor.assess(img, {'bbox': [80, 80, 240, 240]}, capture_source='camera')
        self.assertIn(out['status'], {'LIVE_EVIDENCE', 'PRINT_ATTACK_SUSPECTED', 'SCREEN_REPLAY_SUSPECTED', 'LIVENESS_REVIEW'})
        self.assertTrue(out['advisory_only'])
        self.assertFalse(out['validated_liveness'])
        self.assertIsNotNone(out['scores'])
        self.assertAlmostEqual(sum(out['scores'].values()), 1.0, places=2)


if __name__ == '__main__':
    unittest.main()
