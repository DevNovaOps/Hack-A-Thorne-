"""Face image quality assessment with three objective tiers: GOOD, DEGRADED (usable), and UNUSABLE.

Soft/moderate degradations (typical of scanned passports, minor glare, or slight softness)
mark a crop as DEGRADED while remaining usable for comparison with mandatory manual review.
Only severe physical/capture defects (no face, tiny crop, extreme blur, whiteout/blackout,
or extreme side profile) mark a crop as UNUSABLE.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .configuration import FaceEngineConfig


def classify_quality_metrics(
    metrics: dict[str, Any] | None,
    *,
    cfg: FaceEngineConfig | None = None,
) -> dict[str, Any]:
    """Re-classify measured face quality metrics into GOOD / DEGRADED / UNUSABLE tiers."""
    config = cfg or FaceEngineConfig()
    if not isinstance(metrics, dict) or not metrics:
        return {
            'quality_tier': 'UNUSABLE',
            'usable': False,
            'degraded': True,
            'overall_status': 'UNUSABLE',
            'severe_issues': ['Missing face quality measurements.'],
            'soft_issues': [],
            'issues': ['Missing face quality measurements.'],
        }

    severe_issues: list[str] = []
    soft_issues: list[str] = []

    fw = metrics.get('face_width')
    fh = metrics.get('face_height')
    if isinstance(fw, (int, float)) and isinstance(fh, (int, float)):
        min_dim = min(fw, fh)
        if min_dim < config.severe_min_face_size_px:
            severe_issues.append(
                f'Low face resolution ({int(fw)}x{int(fh)} px; severe minimum {config.severe_min_face_size_px} px).'
            )
        elif min_dim < config.min_face_size_px:
            soft_issues.append(
                f'Low face resolution ({int(fw)}x{int(fh)} px; recommended {config.min_face_size_px} px).'
            )

    sharpness = metrics.get('sharpness_laplacian')
    if isinstance(sharpness, (int, float)):
        if sharpness < config.severe_min_sharpness_laplacian:
            severe_issues.append(
                f'Blurry face region (Laplacian variance={sharpness:.1f}; severe minimum {config.severe_min_sharpness_laplacian:.1f}).'
            )
        elif sharpness < config.min_sharpness_laplacian:
            soft_issues.append(
                f'Moderately soft/blurred face region (Laplacian variance={sharpness:.1f}).'
            )

    mean_brightness = metrics.get('mean_brightness')
    under_ratio = metrics.get('underexposed_ratio')
    over_ratio = metrics.get('overexposed_ratio')
    if isinstance(mean_brightness, (int, float)) or isinstance(under_ratio, (int, float)):
        mb = float(mean_brightness) if isinstance(mean_brightness, (int, float)) else 128.0
        ur = float(under_ratio) if isinstance(under_ratio, (int, float)) else 0.0
        if mb < config.severe_min_brightness or ur >= config.severe_underexposed_ratio:
            severe_issues.append(
                f'Severely underexposed/dark face region (mean brightness={mb:.1f}, dark ratio={ur:.2f}).'
            )
        elif mb < config.min_brightness or ur >= config.max_underexposed_ratio:
            soft_issues.append(
                f'Moderately dark/shadowed face region (mean brightness={mb:.1f}).'
            )

    if isinstance(mean_brightness, (int, float)) or isinstance(over_ratio, (int, float)):
        mb = float(mean_brightness) if isinstance(mean_brightness, (int, float)) else 128.0
        ovr = float(over_ratio) if isinstance(over_ratio, (int, float)) else 0.0
        if mb > config.severe_max_brightness or ovr >= config.severe_overexposed_ratio:
            severe_issues.append(
                f'Overexposed/severe glare on face region (mean brightness={mb:.1f}, glare ratio={ovr:.2f}).'
            )
        elif mb > config.max_brightness or ovr >= config.max_overexposed_ratio:
            soft_issues.append(
                f'Moderate brightness/glare on face region (mean brightness={mb:.1f}, glare ratio={ovr:.2f}).'
            )

    yaw_ratio = metrics.get('yaw_ratio')
    if isinstance(yaw_ratio, (int, float)):
        if yaw_ratio > config.severe_max_yaw_ratio:
            severe_issues.append(
                f'Extreme head turn / yaw pose detected (yaw ratio={yaw_ratio:.2f}).'
            )
        elif yaw_ratio > config.max_yaw_ratio:
            soft_issues.append(
                f'Moderate head turn / yaw pose detected (yaw ratio={yaw_ratio:.2f}).'
            )

    if severe_issues:
        tier = 'UNUSABLE'
        usable = False
        degraded = True
        overall = 'UNUSABLE'
    elif soft_issues:
        tier = 'DEGRADED'
        usable = True
        degraded = True
        overall = 'DEGRADED'
    else:
        tier = 'GOOD'
        usable = True
        degraded = False
        overall = 'GOOD'

    return {
        'quality_tier': tier,
        'usable': usable,
        'degraded': degraded,
        'overall_status': overall,
        'severe_issues': severe_issues,
        'soft_issues': soft_issues,
        'issues': severe_issues + soft_issues,
    }


def resolve_quality_tier(quality: dict[str, Any] | None, *, cfg: FaceEngineConfig | None = None) -> str:
    """Resolve GOOD / DEGRADED / UNUSABLE consistently for both new and legacy persisted records."""
    if not isinstance(quality, dict):
        return 'UNUSABLE'
    status = str(quality.get('overall_status') or '').upper()
    if status in {'NO_FACE', 'TOO_SMALL', 'UNUSABLE'}:
        return 'UNUSABLE'
    if quality.get('quality_tier') in {'GOOD', 'DEGRADED', 'UNUSABLE'}:
        return str(quality['quality_tier'])
    metrics = quality.get('metrics')
    if isinstance(metrics, dict) and metrics:
        return classify_quality_metrics(metrics, cfg=cfg)['quality_tier']
    if 'usable' in quality:
        return 'GOOD' if bool(quality['usable']) else 'UNUSABLE'
    return 'UNUSABLE'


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
            'degraded': True,
            'quality_tier': 'UNUSABLE',
            'overall_status': 'NO_FACE',
            'severe_issues': ['No face detected in image.'],
            'soft_issues': [],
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
            'degraded': True,
            'quality_tier': 'UNUSABLE',
            'overall_status': 'TOO_SMALL',
            'severe_issues': ['Detected face crop is empty or too small.'],
            'soft_issues': [],
            'issues': ['Detected face crop is empty or too small.'],
            'metrics': {'face_width': fw, 'face_height': fh, 'image_width': int(w), 'image_height': int(h)},
        }

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(gray.mean())
    overexposed_ratio = float(np.mean(gray >= 248))
    underexposed_ratio = float(np.mean(gray <= 12))

    yaw_ratio = None
    lm = face_info.get('landmarks')
    if lm and len(lm) == 5:
        re_pt, le_pt, nose_pt = lm[0], lm[1], lm[2]
        eye_mid_x = 0.5 * (float(re_pt[0]) + float(le_pt[0]))
        eye_span = max(1.0, abs(float(le_pt[0]) - float(re_pt[0])))
        yaw_ratio = abs(float(nose_pt[0]) - eye_mid_x) / eye_span

    metrics = {
        'face_width': int(fw),
        'face_height': int(fh),
        'image_width': int(w),
        'image_height': int(h),
        'sharpness_laplacian': round(sharpness, 2),
        'mean_brightness': round(mean_brightness, 2),
        'overexposed_ratio': round(overexposed_ratio, 4),
        'underexposed_ratio': round(underexposed_ratio, 4),
        'yaw_ratio': round(yaw_ratio, 3) if yaw_ratio is not None else None,
    }
    classified = classify_quality_metrics(metrics, cfg=config)
    return {
        **classified,
        'metrics': metrics,
    }
