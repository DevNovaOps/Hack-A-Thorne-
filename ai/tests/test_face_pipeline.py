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
        self.assertEqual(out['presentation_status'], 'INSUFFICIENT EVIDENCE')
        self.assertIsNone(out['similarity_score'])
        self.assertEqual(out['liveness']['status'], 'LIVENESS_NOT_VERIFIED')
        self.assertTrue(out['manual_review_required'])
        stage_map = {s['stage']: s['status'] for s in out['stages']}
        self.assertEqual(len(out['stages']), 9)
        self.assertEqual(stage_map['face_alignment'], 'SKIPPED')
        self.assertEqual(stage_map['embedding_generation'], 'SKIPPED')
        self.assertEqual(stage_map['similarity_analysis'], 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(stage_map['officer_review'], 'PENDING')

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
        self.assertEqual(out['presentation_status'], 'HIGH SIMILARITY DETECTED')
        self.assertEqual(out['similarity_interpretation'], 'HIGH SIMILARITY DETECTED (EXPERIMENTAL)')
        self.assertEqual(out['liveness']['status'], 'LIVENESS_NOT_VERIFIED')
        self.assertEqual(len(out['stages']), 9)
        stage_map = {s['stage']: s['status'] for s in out['stages']}
        self.assertEqual(stage_map['face_alignment'], 'COMPLETED')
        self.assertEqual(stage_map['embedding_generation'], 'COMPLETED')
        self.assertEqual(stage_map['similarity_analysis'], 'HIGH_SIMILARITY_DETECTED')
        self.assertEqual(stage_map['liveness_assessment'], 'NOT_VERIFIED')
        self.assertEqual(stage_map['officer_review'], 'PENDING_REVIEW')
        # Raw 128-D embedding vectors MUST never appear anywhere in the returned payload
        self.assertNotIn('embedding', out)
        self.assertNotIn('doc_embedding', out)
        self.assertNotIn('selfie_embedding', out)
        self.assertNotIn('embedding_vector', out)

    def test_portrait_hint_crop_maps_bbox_back_to_full_document_coordinates(self):
        pipe = FaceVerificationPipeline()
        # Landscape document (800x400) with portrait on left side
        doc_bytes = _png_bytes(np.full((400, 800, 3), 210, dtype=np.uint8))
        selfie_bytes = _png_bytes(np.full((300, 300, 3), 180, dtype=np.uint8))
        hint = {'nx1': 0.10, 'ny1': 0.20, 'nx2': 0.30, 'ny2': 0.70}
        # Hint padded by 25%: x=[40..280] (w=240), y=[30..330] (h=300)
        local_face = {
            'bbox': [40, 50, 140, 180],
            'normalized_bbox': {'nx1': 40 / 240, 'ny1': 50 / 300, 'nx2': 140 / 240, 'ny2': 180 / 300, 'image_width': 240, 'image_height': 300},
            'landmarks': [[70, 90], [110, 90], [90, 120], [75, 150], [105, 150]],
            'detection_score': 0.96,
            'area': 13000,
        }
        v_same = np.ones(128, dtype=np.float32) / np.sqrt(128.0)
        with patch.object(pipe.detector, 'detect', side_effect=[[local_face], [local_face]]), patch.object(
            pipe.embedder, 'extract_embedding', side_effect=[(np.zeros((112, 112, 3), dtype=np.uint8), v_same), (np.zeros((112, 112, 3), dtype=np.uint8), v_same)]
        ), patch('ai.face_verification.pipeline.assess_face_quality', return_value={'usable': True, 'overall_status': 'GOOD', 'issues': [], 'metrics': {}}):
            out = pipe.verify_bytes(doc_bytes, selfie_bytes, portrait_box_hint=hint, capture_source='upload')
        mapped = out['document_face']
        self.assertEqual(mapped['bbox'], [80, 80, 180, 210])
        self.assertAlmostEqual(mapped['normalized_bbox']['nx1'], 80 / 800, places=3)
        self.assertAlmostEqual(mapped['normalized_bbox']['ny1'], 80 / 400, places=3)
        self.assertEqual(mapped['normalized_bbox']['image_width'], 800)
        self.assertEqual(mapped['normalized_bbox']['image_height'], 400)

    def test_aspect_preserving_fallback_alignment_and_document_high_res(self):
        from ai.face_verification.alignment import align_face_for_sface

        # Tall rectangular portrait bbox (100x160) should be padded to square, never stretched
        canvas = np.zeros((300, 300, 3), dtype=np.uint8)
        canvas[70:230, 100:200] = (40, 180, 90)
        aligned = align_face_for_sface(canvas, {'bbox': [100, 70, 200, 230]}, recognizer=None, apply_color_norm=False)
        self.assertEqual(aligned.shape, (112, 112, 3))
        # Side margins contain zero-padded columns -> proves aspect ratio preserved
        self.assertEqual(int(aligned[56, 5].mean()), 0)
        self.assertGreater(int(aligned[56, 56].mean()), 80)

        # High-res 2200x1500 passport scan MUST NOT be downscaled to 1600px
        pipe = FaceVerificationPipeline()
        hi_doc = _png_bytes(np.full((1500, 2200, 3), 185, dtype=np.uint8))
        selfie = _png_bytes(np.full((400, 400, 3), 185, dtype=np.uint8))
        fake_face = {'bbox': [100, 100, 240, 280], 'normalized_bbox': {'nx1': 0.04, 'ny1': 0.06, 'nx2': 0.11, 'ny2': 0.19, 'image_width': 2200, 'image_height': 1500}, 'landmarks': [[140, 160], [200, 160], [170, 200], [145, 240], [195, 240]], 'detection_score': 0.97, 'area': 25200}
        v_same = np.ones(128, dtype=np.float32) / np.sqrt(128.0)
        with patch.object(pipe.detector, 'detect', return_value=[fake_face]), patch.object(
            pipe.embedder, 'extract_embedding', side_effect=[(np.zeros((112, 112, 3), dtype=np.uint8), v_same), (np.zeros((112, 112, 3), dtype=np.uint8), v_same)]
        ), patch('ai.face_verification.pipeline.assess_face_quality', return_value={'usable': True, 'quality_tier': 'GOOD', 'overall_status': 'GOOD', 'issues': [], 'metrics': {}}):
            out = pipe.verify_bytes(hi_doc, selfie, capture_source='upload')
        self.assertEqual(out['document_image_meta']['working_size'], [2200, 1500])
        self.assertEqual(out['document_image_meta']['scale'], 1.0)


if __name__ == '__main__':
    unittest.main()
