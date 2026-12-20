"""Unit tests for cosine similarity math, boundary thresholds, and uncalibrated guardrails."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.face_verification.configuration import FaceEngineConfig  # noqa: E402
from ai.face_verification.similarity import cosine_similarity, evaluate_similarity_outcome  # noqa: E402


class TestFaceSimilarity(unittest.TestCase):
    def test_cosine_math_and_invalid_vectors(self):
        v = np.array([1.0, 2.0, 3.0], dtype=np.float32)
        self.assertAlmostEqual(cosine_similarity(v, v), 1.0, places=5)
        self.assertAlmostEqual(cosine_similarity(v, -v), -1.0, places=5)
        self.assertAlmostEqual(cosine_similarity(np.array([1.0, 0.0]), np.array([0.0, 1.0])), 0.0, places=5)
        with self.assertRaises(ValueError):
            cosine_similarity(np.zeros(4), np.ones(4))

    def test_uncalibrated_threshold_returns_inconclusive(self):
        good_q = {'usable': True, 'overall_status': 'GOOD'}
        cfg = FaceEngineConfig(threshold_calibrated=False, cosine_match_threshold=0.40, cosine_no_match_threshold=0.25)
        out = evaluate_similarity_outcome(0.88, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(out['outcome'], 'INCONCLUSIVE')
        self.assertTrue(out['manual_review_required'])
        self.assertIn('NOT a percentage probability', out['probability_disclaimer'])

    def test_calibrated_threshold_boundaries(self):
        good_q = {'usable': True, 'overall_status': 'GOOD'}
        bad_q = {'usable': False, 'overall_status': 'DEGRADED'}
        cfg = FaceEngineConfig(threshold_calibrated=True, cosine_match_threshold=0.40, cosine_no_match_threshold=0.25)

        self.assertEqual(evaluate_similarity_outcome(0.40, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)['outcome'], 'MATCH')
        self.assertEqual(evaluate_similarity_outcome(0.32, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)['outcome'], 'INCONCLUSIVE')
        self.assertEqual(evaluate_similarity_outcome(0.25, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)['outcome'], 'NO_MATCH')
        # Poor quality MUST yield INCONCLUSIVE instead of identity mismatch
        self.assertEqual(evaluate_similarity_outcome(0.05, doc_quality=good_q, selfie_quality=bad_q, cfg=cfg)['outcome'], 'INCONCLUSIVE')


if __name__ == '__main__':
    unittest.main()
