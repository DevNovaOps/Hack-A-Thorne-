"""Face image quality assessment: blur, exposure, size, and landmark-based yaw/pose check."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .configuration import FaceEngineConfig


def assess_face_quality(
    bgr_image: np.ndarray,
    face_info: dict[str, Any] | None,
    *,
    cfg: FaceEngineConfig | None = None,
) -> dict[str, Any]:
    """Compute objective, explainable image quality checks for a detected face region."""
    config = cfg or FaceEngineConfig()
    if face_info is None:
        return {
            'usable': False,
            'overall_status': 'NO_FACE',
            'issues': ['No face detected in image.'],
            'metrics': {},
        }

    h, w = bgr_image.shape[:2]
    x1, y1, x2, y2 = face_info['bbox']
    x1, y1 = max(0, int(x1)), max(0, int(y1))
    x2, y2 = min(w, int(x2)), min(h, int(y2))
    crop = bgr_image[y1:y2, x1:x2]
    fw, fh = max(0, x2 - x1), max(0, y2 - y1)
    if crop.size == 0 or fw < 8 or fh < 8:
        return {
            'usable': False,
            'overall_status': 'TOO_SMALL',
            'issues': ['Detected face crop is empty or too small.'],
            'metrics': {'face_width': fw, 'face_height': fh},
        }

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(gray.mean())
    overexposed_ratio = float(np.mean(gray >= 248))
    underexposed_ratio = float(np.mean(gray <= 12))

    issues: list[str] = []
    if min(fw, fh) < config.min_face_size_px:
        issues.append(f'Low face resolution ({fw}x{fh} px; minimum {config.min_face_size_px} px).')
    if sharpness < config.min_sharpness_laplacian:
        issues.append(f'Blurry face region (Laplacian variance={sharpness:.1f}).')
    if mean_brightness < config.min_brightness or underexposed_ratio >= 0.25:
        issues.append(f'Underexposed/dark face region (mean brightness={mean_brightness:.1f}).')
    if mean_brightness > config.max_brightness or overexposed_ratio >= 0.20:
        issues.append(f'Overexposed/glare on face region (mean brightness={mean_brightness:.1f}).')

    yaw_ratio = None
    lm = face_info.get('landmarks')
    if lm and len(lm) == 5:
        re_pt, le_pt, nose_pt = lm[0], lm[1], lm[2]
        eye_mid_x = 0.5 * (float(re_pt[0]) + float(le_pt[0]))
        eye_span = max(1.0, abs(float(le_pt[0]) - float(re_pt[0])))
        yaw_ratio = abs(float(nose_pt[0]) - eye_mid_x) / eye_span
        if yaw_ratio > config.max_yaw_ratio:
            issues.append(f'Strong head turn / yaw pose detected (yaw ratio={yaw_ratio:.2f}).')

    usable = len(issues) == 0
    return {
        'usable': usable,
        'overall_status': 'GOOD' if usable else 'DEGRADED',
        'issues': issues,
        'metrics': {
            'face_width': int(fw),
            'face_height': int(fh),
            'sharpness_laplacian': round(sharpness, 2),
            'mean_brightness': round(mean_brightness, 2),
            'overexposed_ratio': round(overexposed_ratio, 4),
            'underexposed_ratio': round(underexposed_ratio, 4),
            'yaw_ratio': round(yaw_ratio, 3) if yaw_ratio is not None else None,
        },
    }
