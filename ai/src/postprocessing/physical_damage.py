"""Explainable physical-damage & image-quality assessment (strictly separate from AI tampering scores).

Uses classical, deterministic OpenCV/NumPy image-processing checks to surface:
  - Crease and fold candidates (long interior linear shading discontinuities)
  - Tear and missing-region cues (outer contour concavity / border voids)
  - Stain and discoloration patches (local chromatic/luminance background deviation)
  - Blur, sharpness, resolution, and 8x8 JPEG compression degradation
  - Perspective distortion and uneven illumination / glare gradients

IMPORTANT:
  - Physical damage indicators NEVER alter TruFor's raw manipulation_score.
  - Physical damage is NEVER treated as proof of authenticity or forgery.
  - Raw model scores are NEVER converted into calibrated fraud probabilities.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _estimate_jpeg_blockiness(gray: np.ndarray) -> float:
    """Measure average 8x8 grid boundary gradient ratio relative to interior pixel differences."""
    h, w = gray.shape[:2]
    if h < 32 or w < 32:
        return 1.0
    g = gray.astype(np.float32)
    dh = np.abs(np.diff(g, axis=1))
    dv = np.abs(np.diff(g, axis=0))

    h_cols = np.arange(7, w - 1, 8)
    v_rows = np.arange(7, h - 1, 8)
    if h_cols.size == 0 or v_rows.size == 0:
        return 1.0

    boundary_h = float(dh[:, h_cols].mean())
    mask_h = np.ones(w - 1, dtype=bool)
    mask_h[h_cols] = False
    interior_h = float(dh[:, mask_h].mean()) if mask_h.any() else 1.0

    boundary_v = float(dv[v_rows, :].mean())
    mask_v = np.ones(h - 1, dtype=bool)
    mask_v[v_rows] = False
    interior_v = float(dv[mask_v, :].mean()) if mask_v.any() else 1.0

    ratio_h = boundary_h / max(1e-3, interior_h)
    ratio_v = boundary_v / max(1e-3, interior_v)
    return round(float((ratio_h + ratio_v) * 0.5), 4)


def _detect_creases_and_folds(gray: np.ndarray) -> dict[str, Any]:
    """Detect long interior linear shading ridges/valleys indicative of physical folds or creases."""
    h, w = gray.shape[:2]
    mx, my = max(6, int(w * 0.05)), max(6, int(h * 0.05))
    inner = gray[my:h - my, mx:w - mx]
    ih, iw = inner.shape[:2]
    if ih < 40 or iw < 40:
        return {'detected': False, 'severity': 'NONE', 'line_count': 0, 'diagonal_count': 0, 'max_length_ratio': 0.0, 'note': 'Image too small for crease check.'}

    # Suppress fine printed text strokes via morphological opening/closing + black/top-hat ridge response
    smooth = cv2.GaussianBlur(inner, (5, 5), 0)
    k_long = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    blackhat = cv2.morphologyEx(smooth, cv2.MORPH_BLACKHAT, k_long)
    tophat = cv2.morphologyEx(smooth, cv2.MORPH_TOPHAT, k_long)
    ridge = cv2.max(blackhat, tophat)
    # Strong shading ridges (folds cast soft shadows across the paper, distinct from uniform flat backgrounds)
    thresh_val = max(24.0, float(np.percentile(ridge, 96.5)))
    binary = (ridge >= thresh_val).astype(np.uint8) * 255
    edges = cv2.Canny(binary, 40, 120)

    min_len = max(40, int(min(ih, iw) * 0.24))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180.0, threshold=max(35, min_len // 2), minLineLength=min_len, maxLineGap=14)

    fold_lines = []
    diagonal_count = 0
    max_ratio = 0.0
    if lines is not None:
        diag_norm = float(np.hypot(ih, iw))
        for seg in lines:
            x1, y1, x2, y2 = np.asarray(seg).reshape(4)
            length = float(np.hypot(x2 - x1, y2 - y1))
            angle = abs(float(np.degrees(np.arctan2(y2 - y1, x2 - x1))))
            if angle > 90.0:
                angle = 180.0 - angle
            # Skip strictly horizontal/vertical rule-like printed borders near outer edges
            is_diag = 6.0 <= angle <= 84.0
            near_edge = (min(x1, x2) < iw * 0.04 and max(x1, x2) < iw * 0.08) or (min(y1, y2) < ih * 0.04 and max(y1, y2) < ih * 0.08)
            if near_edge:
                continue
            # Check low-frequency luminance step or narrow shadow ridge across midpoint perpendicular
            mid_x, mid_y = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            rad = np.arctan2(y2 - y1, x2 - x1) + np.pi * 0.5
            ox, oy = int(round(np.cos(rad) * 8)), int(round(np.sin(rad) * 8))
            px1 = int(np.clip(round(mid_x + ox), 0, iw - 1))
            py1 = int(np.clip(round(mid_y + oy), 0, ih - 1))
            px2 = int(np.clip(round(mid_x - ox), 0, iw - 1))
            py2 = int(np.clip(round(mid_y - oy), 0, ih - 1))
            pmx = int(np.clip(round(mid_x), 0, iw - 1))
            pmy = int(np.clip(round(mid_y), 0, ih - 1))
            side_mean = 0.5 * (float(smooth[py1, px1]) + float(smooth[py2, px2]))
            ridge_contrast = abs(float(smooth[pmy, pmx]) - side_mean)
            side_step = abs(float(smooth[py1, px1]) - float(smooth[py2, px2]))
            if ridge_contrast >= 5.0 or side_step >= 7.0 or is_diag:
                fold_lines.append((int(x1 + mx), int(y1 + my), int(x2 + mx), int(y2 + my)))
                if is_diag:
                    diagonal_count += 1
                max_ratio = max(max_ratio, length / max(1.0, diag_norm))

    line_count = len(fold_lines)
    if diagonal_count >= 2 or line_count >= 5:
        severity = 'SIGNIFICANT' if (diagonal_count >= 4 or line_count >= 10) else 'MODERATE'
        detected = True
    elif line_count >= 2 or max_ratio >= 0.30:
        severity = 'LOW'
        detected = True
    else:
        severity = 'NONE'
        detected = False

    return {
        'detected': detected,
        'severity': severity,
        'line_count': line_count,
        'diagonal_count': diagonal_count,
        'max_length_ratio': round(max_ratio, 4),
        'note': (
            f'Detected {line_count} long interior linear ridge/fold candidate(s) '
            f'({diagonal_count} diagonal).'
            if detected
            else 'No prominent interior fold or crease lines detected.'
        ),
    }


def _detect_tears_and_missing_regions(gray: np.ndarray) -> dict[str, Any]:
    """Detect irregular border cutouts, torn edges, or large solid missing-region voids."""
    h, w = gray.shape[:2]
    total_area = float(max(1, h * w))
    # Estimate outer background value from 1px border strip
    border_pixels = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    bg_med = float(np.median(border_pixels))
    is_light_bg = bg_med >= 220.0
    is_dark_bg = bg_med <= 35.0

    solidity = 1.0
    corner_void_ratio = 0.0
    irregular_cutouts = 0
    poly_vertices = 4

    if is_light_bg or is_dark_bg:
        if is_light_bg:
            doc_mask = (gray < min(244, bg_med - 10)).astype(np.uint8) * 255
        else:
            doc_mask = (gray > max(12, bg_med + 10)).astype(np.uint8) * 255
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
        doc_mask = cv2.morphologyEx(doc_mask, cv2.MORPH_CLOSE, k)
        contours, _ = cv2.findContours(doc_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest = max(contours, key=cv2.contourArea)
            area = float(cv2.contourArea(largest))
            if 0.20 * total_area <= area <= 0.995 * total_area:
                hull = cv2.convexHull(largest)
                hull_area = float(cv2.contourArea(hull))
                solidity = area / max(1.0, hull_area)
                approx = cv2.approxPolyDP(hull, 0.015 * cv2.arcLength(hull, True), True)
                poly_vertices = len(approx)
                if hull_area > 0:
                    defects_mask = np.zeros_like(doc_mask)
                    cv2.drawContours(defects_mask, [hull], -1, 255, thickness=-1)
                    cv2.drawContours(defects_mask, [largest], -1, 0, thickness=-1)
                    d_cnts, _ = cv2.findContours(defects_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    for dc in d_cnts:
                        if cv2.contourArea(dc) >= 0.008 * total_area:
                            irregular_cutouts += 1
                bx, by, bw, bh = cv2.boundingRect(largest)
                corner_void_ratio = max(0.0, 1.0 - (area / max(1.0, float(bw * bh))))

    # Also detect jagged interior pure-white/pure-black missing patches (e.g. ripped corner or hole)
    extreme_mask = ((gray >= 253) | (gray <= 2)).astype(np.uint8) * 255
    interior_margin_x, interior_margin_y = max(4, int(w * 0.06)), max(4, int(h * 0.06))
    inner_ext = extreme_mask[interior_margin_y:h - interior_margin_y, interior_margin_x:w - interior_margin_x]
    inner_void_ratio = float(cv2.countNonZero(inner_ext)) / float(max(1, inner_ext.size))

    # A clean rectangular card has 4 hull vertices & tiny corner void; a torn corner yields >=5 hull vertices + void
    diagonal_corner_tear = poly_vertices >= 5 and corner_void_ratio >= 0.02
    detected = (
        solidity < 0.94
        or irregular_cutouts >= 1
        or corner_void_ratio > 0.14
        or inner_void_ratio > 0.18
        or diagonal_corner_tear
    )
    if solidity < 0.85 or irregular_cutouts >= 2 or corner_void_ratio > 0.22:
        severity = 'SIGNIFICANT'
    elif detected:
        severity = 'MODERATE' if (solidity < 0.91 or irregular_cutouts >= 1 or corner_void_ratio >= 0.04) else 'LOW'
    else:
        severity = 'NONE'

    return {
        'detected': detected,
        'severity': severity,
        'contour_solidity': round(float(solidity), 4),
        'hull_vertices': int(poly_vertices),
        'irregular_cutouts': int(irregular_cutouts),
        'corner_void_ratio': round(float(corner_void_ratio), 4),
        'extreme_interior_void_ratio': round(float(inner_void_ratio), 4),
        'note': (
            f'Boundary solidity={solidity:.3f}, hull vertices={poly_vertices}, '
            f'cutouts={irregular_cutouts}, corner void ratio={corner_void_ratio:.3f}.'
            if detected
            else 'No prominent tears or missing document boundary regions detected.'
        ),
    }


def _detect_stains_and_discoloration(bgr: np.ndarray) -> dict[str, Any]:
    """Detect diffuse low-frequency chromatic/luminance blotches relative to global background tone."""
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)

    # Blur heavily to suppress crisp printed text/lines and isolate broad discoloration/stain blotches
    lab_bg = cv2.GaussianBlur(lab, (41, 41), 0)
    l_med = float(np.median(lab_bg[:, :, 0]))
    a_med = float(np.median(lab_bg[:, :, 1]))
    b_med = float(np.median(lab_bg[:, :, 2]))

    delta_e = np.sqrt(
        (lab_bg[:, :, 0] - l_med) ** 2 * 0.45
        + (lab_bg[:, :, 1] - a_med) ** 2
        + (lab_bg[:, :, 2] - b_med) ** 2
    )
    # Ignore bright white paper borders and high-saturation compact logos/stamps
    sat = hsv[:, :, 1]
    blotch_mask = ((delta_e >= 22.0) & (sat >= 28) & (sat <= 190)).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))
    blotch_mask = cv2.morphologyEx(blotch_mask, cv2.MORPH_OPEN, k)

    cnts, _ = cv2.findContours(blotch_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    total_area = float(max(1, h * w))
    blotch_area = 0.0
    blotch_count = 0
    for c in cnts:
        area = float(cv2.contourArea(c))
        if 0.008 * total_area <= area <= 0.35 * total_area:
            blotch_count += 1
            blotch_area += area

    area_ratio = blotch_area / total_area
    if area_ratio >= 0.06 or blotch_count >= 4:
        severity = 'MODERATE'
        detected = True
    elif area_ratio >= 0.015 or blotch_count >= 2:
        severity = 'LOW'
        detected = True
    else:
        severity = 'NONE'
        detected = False

    return {
        'detected': detected,
        'severity': severity,
        'patch_count': int(blotch_count),
        'affected_area_ratio': round(float(area_ratio), 4),
        'note': (
            f'Identified {blotch_count} diffuse discoloration/stain-like patch(es) '
            f'covering {area_ratio * 100:.1f}% of the page (note: stamps or portraits can overlap).'
            if detected
            else 'No broad stain or discoloration patches detected.'
        ),
    }


def _assess_blur_and_quality(gray: np.ndarray, bgr: np.ndarray) -> dict[str, Any]:
    """Assess focus sharpness (Laplacian variance), gradient energy, resolution, and JPEG blockiness."""
    h, w = gray.shape[:2]
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    tenengrad = float(np.mean(gx * gx + gy * gy))
    blockiness = _estimate_jpeg_blockiness(gray)
    min_dim = min(h, w)

    limitations = []
    if lap_var < 60.0:
        blur_level = 'BLURRY'
        limitations.append(f'Low sharpness / blur detected (Laplacian variance={lap_var:.1f}).')
    elif lap_var < 120.0:
        blur_level = 'MODERATELY_SOFT'
        limitations.append(f'Moderately soft focus (Laplacian variance={lap_var:.1f}).')
    else:
        blur_level = 'SHARP'

    if blockiness >= 1.28:
        limitations.append(f'Strong 8x8 JPEG compression blockiness detected (ratio={blockiness:.3f}).')
    if min_dim < 400:
        limitations.append(f'Low input resolution ({w}x{h}); fine tampering cues may be lost.')

    return {
        'blur_level': blur_level,
        'laplacian_variance': round(lap_var, 2),
        'tenengrad_energy': round(tenengrad, 2),
        'jpeg_blockiness_ratio': blockiness,
        'resolution': [int(w), int(h)],
        'limitations': limitations,
    }


def _assess_perspective_and_illumination(gray: np.ndarray) -> dict[str, Any]:
    """Assess uneven illumination/glare spread and outer document perspective skew."""
    h, w = gray.shape[:2]
    # 4x4 coarse luminance grid for shadow/glare gradient measurement
    grid_means = []
    for r in range(4):
        for c in range(4):
            y1, y2 = int(r * h / 4), int((r + 1) * h / 4)
            x1, x2 = int(c * w / 4), int((c + 1) * w / 4)
            if y2 > y1 and x2 > x1:
                grid_means.append(float(gray[y1:y2, x1:x2].mean()))
    lum_spread = (max(grid_means) - min(grid_means)) if grid_means else 0.0
    glare_ratio = float(np.mean(gray >= 250))

    # Perspective quad skew estimate
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 50, 150)
    cnts, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    perspective_skew_deg = 0.0
    trapezoid_ratio = 0.0
    if cnts:
        largest = max(cnts, key=cv2.contourArea)
        if cv2.contourArea(largest) >= 0.20 * float(h * w):
            peri = cv2.arcLength(largest, True)
            approx = cv2.approxPolyDP(largest, 0.02 * peri, True)
            if len(approx) == 4:
                pts = approx.reshape(4, 2).astype(np.float32)
                s = pts.sum(axis=1)
                d = np.diff(pts, axis=1).reshape(-1)
                tl, br = pts[np.argmin(s)], pts[np.argmax(s)]
                tr, bl = pts[np.argmin(d)], pts[np.argmax(d)]
                top_len = float(np.linalg.norm(tr - tl))
                bot_len = float(np.linalg.norm(br - bl))
                left_len = float(np.linalg.norm(bl - tl))
                right_len = float(np.linalg.norm(br - tr))
                trapezoid_ratio = max(
                    abs(top_len - bot_len) / max(1.0, max(top_len, bot_len)),
                    abs(left_len - right_len) / max(1.0, max(left_len, right_len)),
                )
                top_ang = abs(float(np.degrees(np.arctan2(tr[1] - tl[1], tr[0] - tl[0]))))
                perspective_skew_deg = min(top_ang, abs(180.0 - top_ang))

    uneven_illum = lum_spread >= 55.0
    skew_detected = perspective_skew_deg >= 4.0 or trapezoid_ratio >= 0.08
    limitations = []
    if uneven_illum:
        limitations.append(f'Uneven illumination or shadow gradient across page (luminance spread={lum_spread:.1f}).')
    if glare_ratio >= 0.12:
        limitations.append(f'Significant bright/overexposed area ({glare_ratio * 100:.1f}% near-white pixels).')
    if skew_detected:
        limitations.append(
            f'Perspective distortion / skew detected (angle={perspective_skew_deg:.1f} deg, '
            f'trapezoid asymmetry={trapezoid_ratio:.2f}).'
        )

    return {
        'uneven_illumination': uneven_illum,
        'luminance_spread': round(float(lum_spread), 2),
        'glare_pixel_ratio': round(float(glare_ratio), 4),
        'perspective_distortion_detected': skew_detected,
        'perspective_skew_deg': round(float(perspective_skew_deg), 2),
        'trapezoid_asymmetry': round(float(trapezoid_ratio), 4),
        'limitations': limitations,
    }


def assess_physical_damage_and_quality(image_rgb: np.ndarray) -> dict[str, Any]:
    """Run all explainable physical-damage & image-quality checks on an RGB uint8 HxWx3 image.

    Returns a completely separate payload that NEVER alters AI tampering scores.
    """
    bgr = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    creases = _detect_creases_and_folds(gray)
    tears = _detect_tears_and_missing_regions(gray)
    stains = _detect_stains_and_discoloration(bgr)
    quality = _assess_blur_and_quality(gray, bgr)
    geometry = _assess_perspective_and_illumination(gray)

    observations = []
    for key, label, item in (
        ('creases', 'Crease / Fold', creases),
        ('tears', 'Tear / Missing Region', tears),
        ('stains', 'Stain / Discoloration', stains),
    ):
        if item['detected']:
            observations.append(
                {
                    'category': key,
                    'label': label,
                    'severity': item['severity'],
                    'detail': item['note'],
                }
            )

    limitations = list(quality['limitations']) + list(geometry['limitations'])
    has_significant_damage = any(o['severity'] == 'SIGNIFICANT' for o in observations)
    has_moderate_or_more = any(o['severity'] in {'MODERATE', 'SIGNIFICANT'} for o in observations)
    has_any_damage = len(observations) > 0

    if has_significant_damage:
        overall_damage = 'SIGNIFICANT'
    elif has_moderate_or_more:
        overall_damage = 'MODERATE'
    elif has_any_damage:
        overall_damage = 'LOW'
    else:
        overall_damage = 'NONE'

    return {
        'overall_damage_level': overall_damage,
        'damage_detected': has_any_damage,
        'observations': observations,
        'image_quality_limitations': limitations,
        'details': {
            'creases_and_folds': creases,
            'tears_and_missing_regions': tears,
            'stains_and_discoloration': stains,
            'blur_and_quality': quality,
            'perspective_and_illumination': geometry,
        },
        'disclaimer': (
            'Physical damage and image-quality indicators are separate from TruFor AI manipulation scores. '
            'Wear, folds, tears, glare, or compression do not prove authenticity or forgery.'
        ),
    }


def summarize_reliability_and_recommendation(
    *,
    manipulation_score: float | None,
    reliability_map: np.ndarray | None,
    regions: list[dict[str, Any]],
    physical_damage: dict[str, Any],
    anomaly_threshold: float = 0.50,
) -> dict[str, Any]:
    """Build honest model-reliability metrics and human-review guidance without fabricating probabilities."""
    rel_summary: dict[str, Any] = {
        'available': False,
        'overall_mean': None,
        'overall_min': None,
        'low_reliability_pixel_ratio': None,
        'flagged_region_min_reliability': None,
        'level': 'UNKNOWN',
    }
    if reliability_map is not None and reliability_map.size > 0:
        rm = np.asarray(reliability_map, dtype=np.float32)
        mean_r = float(rm.mean())
        min_r = float(rm.min())
        low_ratio = float(np.mean(rm < 0.50))
        reg_rels = [float(r['mean_reliability']) for r in regions if r.get('mean_reliability') is not None]
        reg_min_r = min(reg_rels) if reg_rels else None

        if (reg_min_r is not None and reg_min_r < 0.65) or mean_r < 0.60 or low_ratio >= 0.25:
            rel_level = 'LOW'
        elif (reg_min_r is not None and reg_min_r < 0.80) or mean_r < 0.80:
            rel_level = 'MODERATE'
        else:
            rel_level = 'HIGH'

        rel_summary = {
            'available': True,
            'overall_mean': round(mean_r, 4),
            'overall_min': round(min_r, 4),
            'low_reliability_pixel_ratio': round(low_ratio, 4),
            'flagged_region_min_reliability': round(reg_min_r, 4) if reg_min_r is not None else None,
            'level': rel_level,
        }

    score_high = manipulation_score is not None and manipulation_score >= anomaly_threshold
    has_regions = len(regions) > 0
    damage_level = physical_damage.get('overall_damage_level', 'NONE')
    has_damage = damage_level in {'LOW', 'MODERATE', 'SIGNIFICANT'}
    has_quality_limits = len(physical_damage.get('image_quality_limitations') or []) > 0
    low_region_rel = rel_summary['level'] in {'LOW', 'MODERATE'}

    # Separate recommendation code — NEVER auto-labels damaged documents as forged
    if (score_high or has_regions) and (has_damage or low_region_rel or has_quality_limits):
        rec_code = 'MANUAL_REVIEW_DAMAGE_OR_QUALITY_CAUTION'
        rec_text = (
            'Manual officer review required: TruFor highlighted an anomaly alongside physical damage, '
            'image-quality limitations, or reduced model reliability. Physical wear (folds, tears, '
            'stains, glare, or compression) can trigger false AI signals and cannot be distinguished '
            'from digital tampering automatically.'
        )
    elif score_high or has_regions:
        rec_code = 'MANUAL_REVIEW_HIGH_PRIORITY'
        rec_text = (
            'Manual officer review recommended: TruFor flagged a potential anomaly region with limited '
            'physical-damage evidence. Inspect the original document and corroborating forensic checks '
            '(metadata, copy-move, MRZ/OCR consistency) before drawing any conclusion.'
        )
    elif has_damage:
        rec_code = 'MANUAL_REVIEW_PHYSICAL_DAMAGE'
        rec_text = (
            'Manual review recommended due to physical document damage or degradation. '
            'Low/moderate TruFor signal does not confirm authenticity; damage may obscure security features.'
        )
    else:
        rec_code = 'STANDARD_OFFICER_REVIEW'
        rec_text = (
            'No strong AI manipulation signal or major physical damage detected. '
            'Final authenticity determination remains subject to human review.'
        )

    return {
        'model_reliability': rel_summary,
        'manual_review_recommendation': {
            'code': rec_code,
            'message': rec_text,
            'requires_human_decision': True,
        },
        'score_calibration_notice': (
            'Raw TruFor score is an uncalibrated neural network output in [0, 1], '
            'NOT a calibrated probability of fraud.'
        ),
    }
