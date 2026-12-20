"""SFace (Apache-2.0) deep face embedding extractor via OpenCV FaceRecognizerSF.

Generates genuine 128-D L2-normalized hypersphere embeddings strictly in memory.
Embeddings are never logged, never hardcoded, and never persisted unless explicitly encrypted.
"""

from __future__ import annotations

import threading
from typing import Any

import cv2
import numpy as np

from .alignment import align_face_for_sface
from .configuration import SFACE_LICENSE, SFACE_MODEL_NAME, SFACE_MODEL_VERSION, SFACE_SHA256, FaceEngineConfig
from .detector import sha256_file
from .exceptions import FaceModelUnavailableError


class SFaceEmbedder:
    """Thread-safe wrapper around OpenCV Zoo SFace (Apache 2.0, 128-D ArcFace-family embedding)."""

    def __init__(self, cfg: FaceEngineConfig | None = None, *, verify_checksum: bool = True) -> None:
        self.cfg = cfg or FaceEngineConfig()
        self.verify_checksum = verify_checksum
        self._recognizer = None
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        return self.cfg.sface_path.is_file() and hasattr(cv2, 'FaceRecognizerSF')

    def load(self) -> None:
        if self._recognizer is not None:
            return
        with self._lock:
            if self._recognizer is not None:
                return
            if not hasattr(cv2, 'FaceRecognizerSF'):
                raise FaceModelUnavailableError('Installed OpenCV build lacks cv2.FaceRecognizerSF.')
            if not self.cfg.sface_path.is_file():
                raise FaceModelUnavailableError(
                    f'SFace model not found at {self.cfg.sface_path}. '
                    'Run "python ai/scripts/download_face_models.py" to obtain verified weights.'
                )
            if self.verify_checksum:
                digest = sha256_file(self.cfg.sface_path)
                if digest.lower() != SFACE_SHA256:
                    raise FaceModelUnavailableError(
                        f'SFace SHA-256 mismatch: expected {SFACE_SHA256}, got {digest}.'
                    )
            self._recognizer = cv2.FaceRecognizerSF.create(str(self.cfg.sface_path), '')

    def extract_embedding(
        self,
        bgr_image: np.ndarray,
        face_info: dict[str, Any],
        *,
        apply_color_norm: bool = True,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Align face using 5-point landmarks and return (aligned_bgr_112x112, l2_normalized_embedding_128d)."""
        self.load()
        aligned = align_face_for_sface(
            bgr_image,
            face_info,
            recognizer=self._recognizer,
            apply_color_norm=apply_color_norm,
        )
        with self._lock:
            feat = self._recognizer.feature(aligned)

        vec = np.asarray(feat, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vec))
        if norm <= 1e-8 or not np.isfinite(norm):
            raise FaceModelUnavailableError('SFace produced a degenerate or non-finite embedding vector.')
        return aligned, (vec / norm)

    def metadata(self) -> dict[str, Any]:
        return {
            'name': SFACE_MODEL_NAME,
            'version': SFACE_MODEL_VERSION,
            'license': SFACE_LICENSE,
            'embedding_dim': 128,
            'available': self.is_available(),
            'sha256': SFACE_SHA256,
        }
