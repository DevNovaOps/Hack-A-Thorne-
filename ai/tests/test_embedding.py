"""Unit tests for SFace embedding extractor (real model load, L2 norm, and missing-weights check)."""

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
from ai.face_verification.embedding import SFaceEmbedder  # noqa: E402
from ai.face_verification.exceptions import FaceModelUnavailableError  # noqa: E402


class TestFaceEmbedding(unittest.TestCase):
    def test_missing_sface_weights_raises_honestly(self):
        with tempfile.TemporaryDirectory() as td:
            emb = SFaceEmbedder(FaceEngineConfig(sface_path=Path(td) / 'missing_sface.onnx'))
            with self.assertRaises(FaceModelUnavailableError):
                emb.load()

    def test_real_sface_embedding_is_128d_unit_normalized_and_deterministic(self):
        emb = SFaceEmbedder()
        if not emb.is_available():
            self.skipTest('SFace weights not available locally.')
        rng = np.random.default_rng(7)
        synth = rng.integers(30, 220, size=(200, 200, 3), dtype=np.uint8)
        face = {'bbox': [30, 30, 170, 170]}
        aligned1, v1 = emb.extract_embedding(synth, face)
        _, v2 = emb.extract_embedding(synth, face)
        self.assertEqual(aligned1.shape, (112, 112, 3))
        self.assertEqual(v1.shape, (128,))
        self.assertAlmostEqual(float(np.linalg.norm(v1)), 1.0, places=5)
        self.assertAlmostEqual(float(np.dot(v1, v2)), 1.0, places=5)
        self.assertIn('Apache-2.0', emb.metadata()['license'])


if __name__ == '__main__':
    unittest.main()
