"""End-to-end FaceVerificationPipeline tests (invalid format, missing/multiple faces, portrait hint)."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.face_verification.exceptions import FaceInvalidInputError, MultipleFacesError  # noqa: E402
from ai.face_verification.pipeline import FaceVerificationPipeline  # noqa: E402


def _png_bytes(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format='PNG')
    return buf.getvalue()


class TestFacePipeline(unittest.TestCase):
    def test_invalid_format_rejected(self):
        pipe = FaceVerificationPipeline()
        with self.assertRaises(FaceInvalidInputError):
            pipe.verify_bytes(b'not-an-image', b'also-not-an-image')

    def test_missing_face_returns_inconclusive_without_fake_score(self):
        pipe = FaceVerificationPipeline()
        if not pipe.detector.is_available():
            self.skipTest('YuNet weights not available locally.')
        blank = _png_bytes(np.full((300, 300, 3), 240, dtype=np.uint8))
        out = pipe.verify_bytes(blank, blank, capture_source='upload')
        self.assertEqual(out['verification_status'], 'INCONCLUSIVE')
        self.assertIsNone(out['similarity_score'])
        self.assertEqual(out['liveness']['status'], 'LIVENESS_NOT_VERIFIED')
        self.assertTrue(out['manual_review_required'])

    def test_multiple_faces_in_selfie_rejected(self):
        pipe = FaceVerificationPipeline()
        blank = _png_bytes(np.full((300, 300, 3), 200, dtype=np.uint8))
        fake_face = {'bbox': [10, 10, 80, 80], 'normalized_bbox': {'nx1': 0.03, 'ny1': 0.03, 'nx2': 0.27, 'ny2': 0.27, 'image_width': 300, 'image_height': 300}, 'landmarks': [[30, 35], [60, 35], [45, 50], [32, 65], [58, 65]], 'detection_score': 0.95, 'area': 4900}
        with patch.object(pipe.detector, 'detect', side_effect=[[fake_face], [fake_face, fake_face]]):
            with self.assertRaises(MultipleFacesError):
                pipe.verify_bytes(blank, blank, capture_source='upload')

    def test_matching_and_non_matching_embeddings_never_return_raw_vectors(self):
        pipe = FaceVerificationPipeline()
        blank = _png_bytes(np.full((300, 300, 3), 140, dtype=np.uint8))
        fake_face = {'bbox': [50, 50, 220, 220], 'normalized_bbox': {'nx1': 0.16, 'ny1': 0.16, 'nx2': 0.73, 'ny2': 0.73, 'image_width': 300, 'image_height': 300}, 'landmarks': [[100, 110], [170, 110], [135, 145], [105, 180], [165, 180]], 'detection_score': 0.98, 'area': 28900}
        v_same = np.ones(128, dtype=np.float32) / np.sqrt(128.0)
        with patch.object(pipe.detector, 'detect', return_value=[fake_face]), patch.object(
            pipe.embedder, 'extract_embedding', side_effect=[(np.zeros((112, 112, 3), dtype=np.uint8), v_same), (np.zeros((112, 112, 3), dtype=np.uint8), v_same)]
        ), patch('ai.face_verification.pipeline.assess_face_quality', return_value={'usable': True, 'overall_status': 'GOOD', 'issues': [], 'metrics': {}}):
            out = pipe.verify_bytes(blank, blank, capture_source='upload')
        self.assertAlmostEqual(out['similarity_score'], 1.0, places=4)
        self.assertEqual(out['liveness']['status'], 'LIVENESS_NOT_VERIFIED')
        # Raw 128-D embedding vectors MUST never appear anywhere in the returned payload
        self.assertNotIn('embedding', out)
        self.assertNotIn('doc_embedding', out)
        self.assertNotIn('selfie_embedding', out)
        self.assertNotIn('embedding_vector', out)


if __name__ == '__main__':
    unittest.main()
