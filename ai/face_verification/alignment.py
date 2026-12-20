"""Landmark-based facial alignment compatible with SFace (112x112 canonical crop)."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .exceptions import FaceAlignmentError
from .preprocessing import normalize_aligned_face_colors


def _aspect_preserving_square_crop(bgr_image: np.ndarray, bbox: list[int] | tuple[int, ...]) -> np.ndarray:
    """Extract a square region centered on bbox without squashing facial aspect ratio."""
    h, w = bgr_image.shape[:2]
    x1, y1, x2, y2 = [float(v) for v in bbox]
    bw = max(1.0, x2 - x1)
    bh = max(1.0, y2 - y1)
    side = max(bw, bh)
    cx = x1 + bw * 0.5
    cy = y1 + bh * 0.5
    sx1 = int(round(cx - side * 0.5))
    sy1 = int(round(cy - side * 0.5))
    sx2 = sx1 + int(round(side))
    sy2 = sy1 + int(round(side))

    pad_l = max(0, -sx1)
    pad_t = max(0, -sy1)
    pad_r = max(0, sx2 - w)
    pad_b = max(0, sy2 - h)

    crop = bgr_image[max(0, sy1):min(h, sy2), max(0, sx1):min(w, sx2)]
    if crop.size == 0:
        raise FaceAlignmentError('Empty face bounding box crop.')
    if pad_l or pad_t or pad_r or pad_b:
        crop = cv2.copyMakeBorder(crop, pad_t, pad_b, pad_l, pad_r, cv2.BORDER_REPLICATE)
    return crop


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
            crop = _aspect_preserving_square_crop(bgr_image, face_info['bbox'])
            interp = cv2.INTER_CUBIC if min(crop.shape[:2]) < 112 else cv2.INTER_AREA
            aligned = cv2.resize(crop, (112, 112), interpolation=interp)
    except FaceAlignmentError:
        raise
    except Exception as exc:
        raise FaceAlignmentError(f'Face alignment failed: {exc}') from exc

    if aligned is None or aligned.size == 0:
        raise FaceAlignmentError('Aligned face output was empty.')

    if apply_color_norm:
        aligned = normalize_aligned_face_colors(aligned)
    return aligned
