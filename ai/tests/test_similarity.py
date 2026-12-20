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
        good_q = {'usable': True, 'quality_tier': 'GOOD', 'overall_status': 'GOOD'}
        degraded_usable_q = {
            'usable': False,  # Simulate legacy persisted DEGRADED record
            'overall_status': 'DEGRADED',
            'metrics': {
                'face_width': 110,
                'face_height': 140,
                'sharpness_laplacian': 30.0,
                'mean_brightness': 222.0,
                'overexposed_ratio': 0.25,
                'underexposed_ratio': 0.0,
                'yaw_ratio': 0.1,
            },
        }
        severe_unusable_q = {'usable': False, 'quality_tier': 'UNUSABLE', 'overall_status': 'UNUSABLE'}
        cfg = FaceEngineConfig(threshold_calibrated=False, cosine_match_threshold=0.40, cosine_no_match_threshold=0.25)

        high = evaluate_similarity_outcome(0.8842, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(high['outcome'], 'INCONCLUSIVE')
        self.assertEqual(high['presentation_status'], 'HIGH SIMILARITY DETECTED')
        self.assertEqual(high['similarity_interpretation'], 'HIGH SIMILARITY DETECTED (EXPERIMENTAL)')
        self.assertEqual(high['calibration_status'], 'UNCALIBRATED')
        self.assertTrue(high['manual_review_required'])
        self.assertIn('cannot independently establish identity', high['explanation'])
        self.assertIn('uncalibrated', high['probability_disclaimer'].lower())
        self.assertIn('experimental', high['probability_disclaimer'].lower())
        self.assertIn('NOT a percentage probability', high['probability_disclaimer'])
        self.assertNotIn('88.42%', high['explanation'])

        # Core reported defect: 0.9261 on degraded-but-usable passport portrait MUST NOT return INSUFFICIENT EVIDENCE
        deg = evaluate_similarity_outcome(0.9261, doc_quality=degraded_usable_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(deg['outcome'], 'INCONCLUSIVE')
        self.assertEqual(deg['presentation_status'], 'HIGH SIMILARITY – MANUAL REVIEW')
        self.assertEqual(deg['similarity_interpretation'], 'HIGH SIMILARITY – MANUAL REVIEW (EXPERIMENTAL)')
        self.assertEqual(deg['calibration_status'], 'UNCALIBRATED')
        self.assertTrue(deg['manual_review_required'])

        # Severe unusable crop STILL returns INSUFFICIENT EVIDENCE even with high raw similarity
        sev = evaluate_similarity_outcome(0.9261, doc_quality=severe_unusable_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(sev['outcome'], 'INCONCLUSIVE')
        self.assertEqual(sev['presentation_status'], 'INSUFFICIENT EVIDENCE')
        self.assertEqual(sev['similarity_interpretation'], 'INSUFFICIENT IMAGE QUALITY')

        low = evaluate_similarity_outcome(0.12, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(low['outcome'], 'INCONCLUSIVE')
        self.assertEqual(low['presentation_status'], 'LOW SIMILARITY DETECTED')
        self.assertEqual(low['similarity_interpretation'], 'LOW SIMILARITY DETECTED (EXPERIMENTAL)')
        self.assertEqual(low['calibration_status'], 'UNCALIBRATED')
        self.assertTrue(low['manual_review_required'])

        mid = evaluate_similarity_outcome(0.32, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(mid['outcome'], 'INCONCLUSIVE')
        self.assertEqual(mid['presentation_status'], 'REVIEW REQUIRED')
        self.assertEqual(mid['similarity_interpretation'], 'BORDERLINE RAW SIMILARITY (EXPERIMENTAL)')

    def test_calibrated_threshold_boundaries(self):
        good_q = {'usable': True, 'quality_tier': 'GOOD', 'overall_status': 'GOOD'}
        bad_q = {'usable': False, 'quality_tier': 'UNUSABLE', 'overall_status': 'UNUSABLE'}
        cfg = FaceEngineConfig(threshold_calibrated=True, cosine_match_threshold=0.363, cosine_no_match_threshold=0.25)

        exact_m = evaluate_similarity_outcome(0.363, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(exact_m['outcome'], 'MATCH')
        self.assertEqual(exact_m['presentation_status'], 'HIGH SIMILARITY DETECTED')
        self.assertEqual(exact_m['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')
        self.assertEqual(exact_m['similarity_stage_status'], 'ABOVE_MATCH_THRESHOLD')
        self.assertEqual(exact_m['calibration_status'], 'CALIBRATED')
        self.assertNotIn('uncalibrated', exact_m['probability_disclaimer'].lower())
        self.assertIn('mathematical embedding similarity metric', exact_m['probability_disclaimer'])
        self.assertIn('NOT a percentage probability', exact_m['probability_disclaimer'])

        just_below = evaluate_similarity_outcome(0.3629, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(just_below['outcome'], 'INCONCLUSIVE')
        self.assertEqual(just_below['similarity_interpretation'], 'UNCERTAIN / BORDERLINE')
        self.assertEqual(just_below['similarity_stage_status'], 'UNCERTAIN_BORDERLINE')

        just_above_low = evaluate_similarity_outcome(0.2501, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(just_above_low['outcome'], 'INCONCLUSIVE')
        self.assertEqual(just_above_low['similarity_interpretation'], 'UNCERTAIN / BORDERLINE')

        nm = evaluate_similarity_outcome(0.25, doc_quality=good_q, selfie_quality=good_q, cfg=cfg)
        self.assertEqual(nm['outcome'], 'NO_MATCH')
        self.assertEqual(nm['presentation_status'], 'BELOW MATCH THRESHOLD')
        self.assertEqual(nm['similarity_interpretation'], 'BELOW MATCH THRESHOLD')
        self.assertEqual(nm['similarity_stage_status'], 'BELOW_MATCH_THRESHOLD')

        # Poor quality MUST yield INSUFFICIENT EVIDENCE instead of identity mismatch
        pq = evaluate_similarity_outcome(0.05, doc_quality=good_q, selfie_quality=bad_q, cfg=cfg)
        self.assertEqual(pq['outcome'], 'INCONCLUSIVE')
        self.assertEqual(pq['presentation_status'], 'INSUFFICIENT EVIDENCE')


if __name__ == '__main__':
    unittest.main()
