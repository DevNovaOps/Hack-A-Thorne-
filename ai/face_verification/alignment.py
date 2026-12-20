"""Landmark-based facial alignment compatible with SFace (112x112 canonical crop)."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .exceptions import FaceAlignmentError
from .preprocessing import normalize_aligned_face_colors


def align_face_for_sface(
    bgr_image: np.ndarray,
    face_info: dict[str, Any],
    recognizer=None,
    *,
    apply_color_norm: bool = True,
) -> np.ndarray:
    """Align a detected face using SFace's 5-point similarity transform (never fabricates facial features)."""
    if face_info is None:
        raise FaceAlignmentError('Cannot align: missing face detection metadata.')

    try:
        if recognizer is not None and 'raw_row' in face_info:
            aligned = recognizer.alignCrop(bgr_image, face_info['raw_row'])
        else:
            x1, y1, x2, y2 = face_info['bbox']
            crop = bgr_image[max(0, y1):y2, max(0, x1):x2]
            if crop.size == 0:
                raise FaceAlignmentError('Empty face bounding box crop.')
            aligned = cv2.resize(crop, (112, 112), interpolation=cv2.INTER_LINEAR)
    except FaceAlignmentError:
        raise
    except Exception as exc:
        raise FaceAlignmentError(f'Face alignment failed: {exc}') from exc

    if aligned is None or aligned.size == 0:
        raise FaceAlignmentError('Aligned face output was empty.')

    if apply_color_norm:
        aligned = normalize_aligned_face_colors(aligned)
    return aligned
