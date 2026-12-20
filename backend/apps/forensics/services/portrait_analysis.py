"""Portrait region localization and local boundary/consistency analysis (no face matching)."""

import cv2
import numpy as np

from apps.forensics.models import ForensicDetectionType, ForensicFindingStatus, ForensicSeverity

from .evidence import build_box_payload, make_finding, save_evidence_image
from .image_integrity import _estimate_noise_mad


def _detect_portraits(bgr_image: np.ndarray, gray: np.ndarray) -> tuple[list[tuple[int, int, int, int]], str]:
    """Locate frontal portrait regions using Haar cascade when compiled into OpenCV, else YCrCb skin cluster."""
    cascade_cls = getattr(cv2, 'CascadeClassifier', None)
    cv_data = getattr(cv2, 'data', None)
    if cascade_cls is not None and cv_data is not None:
        cascade_path = cv_data.haarcascades + 'haarcascade_frontalface_default.xml'
        detector = cascade_cls(cascade_path)
        if not detector.empty():
            h, w = gray.shape[:2]
            min_side = max(40, int(min(h, w) * 0.08))
            faces = detector.detectMultiScale(
                gray,
                scaleFactor=1.12,
                minNeighbors=5,
                minSize=(min_side, min_side),
            )
            if faces is not None and len(faces) > 0:
                sorted_faces = sorted(
                    [(int(x), int(y), int(fw), int(fh)) for (x, y, fw, fh) in faces],
                    key=lambda f: f[2] * f[3],
                    reverse=True,
                )
                return sorted_faces[:2], 'OpenCV-HaarFrontalFace'

    # Fallback when headless OpenCV wheel omits CascadeClassifier: locate compact skin-tone portrait region
    h, w = gray.shape[:2]
    ycrcb = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2YCrCb)
    skin_mask = cv2.inRange(ycrcb, (40, 133, 77), (245, 173, 127))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    skin_mask = cv2.morphologyEx(skin_mask, cv2.MORPH_OPEN, kernel)
    skin_mask = cv2.morphologyEx(skin_mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(skin_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = float(h * w) * 0.008
    max_area = float(h * w) * 0.25
    candidates = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue
        x, y, fw, fh = cv2.boundingRect(cnt)
        aspect = fw / max(1.0, float(fh))
        if 0.55 <= aspect <= 1.25:
            candidates.append((int(x), int(y), int(fw), int(fh), area))
    candidates.sort(key=lambda item: item[4], reverse=True)
    return [(x, y, fw, fh) for x, y, fw, fh, _ in candidates[:2]], 'OpenCV-YCrCbPortraitRegion'


def analyze_portrait_regions(
    bgr_image: np.ndarray,
    ela_gray: np.ndarray | None,
    analysis_id,
    page_num: int = 1,
) -> dict:
    """Locate portrait regions and analyze boundary/noise/ELA deltas vs surrounding background.

    Note: Does NOT perform face identity comparison (reserved for Phase 5).
    """
    h, w = bgr_image.shape[:2]
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    faces, method_name = _detect_portraits(bgr_image, gray)

    if not faces:
        return {
            'findings': [
                make_finding(
                    detection_type=ForensicDetectionType.PORTRAIT,
                    status=ForensicFindingStatus.NEEDS_REVIEW,
                    severity=ForensicSeverity.INFO,
                    title='No Portrait Region Automatically Detected',
                    description=(
                        f'Portrait localization ({method_name}) did not identify a clear portrait bounding box on this page. '
                        'Holograms, monochrome prints, small visa photos, or document rotation can prevent automatic localization. '
                        'Identity comparison is scheduled for Phase 5.'
                    ),
                    algorithm_output={'portrait_count': 0, 'method': method_name},
                )
            ],
            'evidence_paths': {},
        }

    # Expand primary face box slightly to approximate the portrait photo rectangle
    fx, fy, fw, fh = faces[0]
    px1 = max(0, int(fx - fw * 0.25))
    py1 = max(0, int(fy - fh * 0.28))
    px2 = min(w, int(fx + fw * 1.25))
    py2 = min(h, int(fy + fh * 1.38))

    portrait_gray = gray[py1:py2, px1:px2]
    portrait_noise = _estimate_noise_mad(portrait_gray)

    # Surround ring background statistics (mask out portrait rectangle)
    bg_mask = np.ones((h, w), dtype=bool)
    bg_mask[py1:py2, px1:px2] = False
    grad_mag = np.hypot(
        cv2.Sobel(gray.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3),
        cv2.Sobel(gray.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3),
    )

    # Border gradient discontinuity right along portrait perimeter (6px band)
    border_band = 6
    b_top = grad_mag[max(0, py1 - border_band):min(h, py1 + border_band), px1:px2]
    b_bot = grad_mag[max(0, py2 - border_band):min(h, py2 + border_band), px1:px2]
    b_left = grad_mag[py1:py2, max(0, px1 - border_band):min(w, px1 + border_band)]
    b_right = grad_mag[py1:py2, max(0, px2 - border_band):min(w, px2 + border_band)]
    border_mean = float(np.mean([float(b.mean()) for b in (b_top, b_bot, b_left, b_right) if b.size]))
    bg_grad_mean = max(1.0, float(grad_mag[bg_mask].mean())) if bg_mask.any() else 1.0
    border_ratio = border_mean / bg_grad_mean

    # Estimate global non-portrait noise using a median patch sample
    bg_noises = []
    step = max(64, min(h, w) // 8)
    for y in range(0, h - 48, step):
        for x in range(0, w - 48, step):
            if x < px2 and x + 48 > px1 and y < py2 and y + 48 > py1:
                continue
            p = gray[y:y + 48, x:x + 48]
            if float(p.std()) >= 6.0:
                bg_noises.append(_estimate_noise_mad(p))
    bg_noise_med = float(np.median(bg_noises)) if bg_noises else portrait_noise
    noise_ratio = portrait_noise / max(0.15, bg_noise_med) if bg_noise_med >= 0.15 else 1.0

    ela_delta = None
    if ela_gray is not None and bg_mask.any():
        p_ela = float(ela_gray[py1:py2, px1:px2].mean())
        b_ela = float(ela_gray[bg_mask].mean())
        ela_delta = round(p_ela - b_ela, 3)

    overlay = bgr_image.copy()
    cv2.rectangle(overlay, (px1, py1), (px2, py2), (255, 190, 0), 3)
    cv2.rectangle(overlay, (fx, fy), (fx + fw, fy + fh), (0, 220, 120), 2)
    portrait_rel = save_evidence_image(analysis_id, 'portrait_overlay', overlay)

    box_payload = build_box_payload(px1, py1, px2, py2, w, h, page=page_num, label='Portrait Region')
    metrics = {
        'method': method_name,
        'portrait_count': len(faces),
        'portrait_box': box_payload,
        'portrait_noise_mad': round(portrait_noise, 3),
        'background_noise_mad': round(bg_noise_med, 3),
        'noise_ratio': round(noise_ratio, 2),
        'perimeter_gradient_ratio': round(border_ratio, 2),
        'ela_delta_vs_background': ela_delta,
        'face_matching_performed': False,
    }

    suspicious_signals = []
    if noise_ratio >= 2.6 or noise_ratio <= 0.32:
        suspicious_signals.append(f'noise ratio {noise_ratio:.2f}x')
    if ela_delta is not None and ela_delta >= 4.0:
        suspicious_signals.append(f'ELA +{ela_delta:.2f}')
    if border_ratio >= 3.2:
        suspicious_signals.append(f'sharp perimeter edge ratio {border_ratio:.2f}x')

    if len(suspicious_signals) >= 2:
        status = ForensicFindingStatus.POTENTIAL_ANOMALY
        severity = ForensicSeverity.MEDIUM
        title = 'Portrait Region Shows Local Consistency Discrepancies'
        desc = (
            f'Primary portrait region flagged {len(suspicious_signals)} indicator(s) '
            f'({", ".join(suspicious_signals)}). Printed ID photos naturally have rectangular frames and '
            'different halftoning than surrounding paper, so these preliminary cues are not validated '
            'proof of replacement. Manual inspection required; face matching belongs to Phase 5.'
        )
    else:
        status = ForensicFindingStatus.NEEDS_REVIEW
        severity = ForensicSeverity.INFO
        title = f'Portrait Region Localized ({len(faces)} face region(s))'
        desc = (
            f'Portrait region preserved for review (noise ratio={noise_ratio:.2f}x, '
            f'perimeter gradient ratio={border_ratio:.2f}x'
            + (f', ELA delta={ela_delta:+.2f}' if ela_delta is not None else '')
            + '). Automated portrait-replacement detection is not calibrated without a labelled dataset; '
            'face identity verification belongs to Phase 5.'
        )

    return {
        'findings': [
            make_finding(
                detection_type=ForensicDetectionType.PORTRAIT,
                status=status,
                severity=severity,
                title=title,
                description=desc,
                algorithm_output=metrics,
                evidence_reference='portrait_overlay',
                bounding_box=box_payload,
            )
        ],
        'evidence_paths': {'portrait_overlay': portrait_rel},
    }
