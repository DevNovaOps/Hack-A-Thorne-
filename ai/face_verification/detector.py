"""YuNet (MIT License) CNN face detection + 5-point landmark extraction via OpenCV FaceDetectorYN."""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .configuration import YUNET_LICENSE, YUNET_MODEL_NAME, YUNET_MODEL_VERSION, YUNET_SHA256, FaceEngineConfig
from .exceptions import FaceModelUnavailableError


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


class YuNetFaceDetector:
    """Thread-safe wrapper around OpenCV Zoo YuNet returning boxes, scores, and 5 landmarks."""

    def __init__(self, cfg: FaceEngineConfig | None = None, *, verify_checksum: bool = True) -> None:
        self.cfg = cfg or FaceEngineConfig()
        self.verify_checksum = verify_checksum
        self._detector = None
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        return self.cfg.yunet_path.is_file() and hasattr(cv2, 'FaceDetectorYN')

    def load(self) -> None:
        if self._detector is not None:
            return
        with self._lock:
            if self._detector is not None:
                return
            if not hasattr(cv2, 'FaceDetectorYN'):
                raise FaceModelUnavailableError('Installed OpenCV build lacks cv2.FaceDetectorYN.')
            if not self.cfg.yunet_path.is_file():
                raise FaceModelUnavailableError(
                    f'YuNet model not found at {self.cfg.yunet_path}. '
                    'Run "python ai/scripts/download_face_models.py" to obtain verified weights.'
                )
            if self.verify_checksum:
                digest = sha256_file(self.cfg.yunet_path)
                if digest.lower() != YUNET_SHA256:
                    raise FaceModelUnavailableError(
                        f'YuNet SHA-256 mismatch: expected {YUNET_SHA256}, got {digest}.'
                    )
            self._detector = cv2.FaceDetectorYN.create(
                str(self.cfg.yunet_path),
                '',
                (320, 320),
                score_threshold=self.cfg.detect_score_threshold,
                nms_threshold=self.cfg.detect_nms_threshold,
                top_k=5000,
            )

    def detect(self, bgr_image: np.ndarray) -> list[dict[str, Any]]:
        """Detect all faces in a BGR image and return normalized/pixel boxes + 5-point landmarks."""
        self.load()
        h, w = bgr_image.shape[:2]
        with self._lock:
            self._detector.setInputSize((w, h))
            _, raw_faces = self._detector.detect(bgr_image)

        results: list[dict[str, Any]] = []
        if raw_faces is None or len(raw_faces) == 0:
            return results

        for row in raw_faces:
            fx, fy, fw, fh = float(row[0]), float(row[1]), float(row[2]), float(row[3])
            x1 = max(0, int(round(fx)))
            y1 = max(0, int(round(fy)))
            x2 = min(w, int(round(fx + fw)))
            y2 = min(h, int(round(fy + fh)))
            landmarks = [
                [round(float(row[4]), 1), round(float(row[5]), 1)],   # right eye
                [round(float(row[6]), 1), round(float(row[7]), 1)],   # left eye
                [round(float(row[8]), 1), round(float(row[9]), 1)],   # nose tip
                [round(float(row[10]), 1), round(float(row[11]), 1)], # right mouth corner
                [round(float(row[12]), 1), round(float(row[13]), 1)], # left mouth corner
            ]
            score = round(float(row[14]), 4)
            results.append(
                {
                    'bbox': [x1, y1, x2, y2],
                    'normalized_bbox': {
                        'nx1': round(x1 / max(1, w), 4),
                        'ny1': round(y1 / max(1, h), 4),
                        'nx2': round(x2 / max(1, w), 4),
                        'ny2': round(y2 / max(1, h), 4),
                        'image_width': int(w),
                        'image_height': int(h),
                    },
                    'landmarks': landmarks,
                    'detection_score': score,
                    'area': max(0, x2 - x1) * max(0, y2 - y1),
                    'raw_row': row.astype(np.float32),
                }
            )

        results.sort(key=lambda f: f['area'], reverse=True)
        return results

    def metadata(self) -> dict[str, Any]:
        return {
            'name': YUNET_MODEL_NAME,
            'version': YUNET_MODEL_VERSION,
            'license': YUNET_LICENSE,
            'available': self.is_available(),
            'sha256': YUNET_SHA256,
        }
