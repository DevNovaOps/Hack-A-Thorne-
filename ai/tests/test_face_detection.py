"""Unit tests for YuNet face detection, missing/multiple faces, and missing-weights handling."""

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
from ai.face_verification.detector import YuNetFaceDetector  # noqa: E402
from ai.face_verification.exceptions import FaceModelUnavailableError  # noqa: E402


class TestFaceDetection(unittest.TestCase):
    def test_missing_weights_raises_honestly(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = FaceEngineConfig(yunet_path=Path(td) / 'missing_yunet.onnx')
            det = YuNetFaceDetector(cfg)
            self.assertFalse(det.is_available())
            with self.assertRaises(FaceModelUnavailableError):
                det.load()

    def test_blank_image_returns_no_faces(self):
        det = YuNetFaceDetector()
        if not det.is_available():
            self.skipTest('YuNet weights not available locally.')
        blank = np.full((320, 320, 3), 235, dtype=np.uint8)
        faces = det.detect(blank)
        self.assertEqual(faces, [])

    def test_bad_checksum_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / 'bad.onnx'
            bad.write_bytes(b'corrupted-model')
            det = YuNetFaceDetector(FaceEngineConfig(yunet_path=bad), verify_checksum=True)
            with self.assertRaises(FaceModelUnavailableError):
                det.load()

    def test_metadata_declares_mit_license(self):
        meta = YuNetFaceDetector().metadata()
        self.assertIn('MIT', meta['license'])


if __name__ == '__main__':
    unittest.main()
