"""Explainable, region-aware physical-damage & reliability-limitation analysis.

Strictly separate from TruFor's uncalibrated neural tampering score:
  - Uses caller-supplied OCR text/MRZ boxes, portrait detections, and stamp/ink regions
    (plus lightweight pixel heuristics where missing) to classify observations into:
      PORTRAIT, SECONDARY_PORTRAIT, STAMP_OR_INK, TEXT, MRZ,
      SECURITY_PATTERN, DOCUMENT_EDGE_CORNER, PAPER_BACKGROUND, UNKNOWN.
  - NEVER classifies a colored stamp, portrait, ghost photo, or security pattern as a stain
    solely because its color differs from surrounding pixels.
  - NEVER converts raw TruFor scores or reliability values into fraud probabilities.
  - Physical damage never proves authenticity or forgery; human review is always required.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _normalize_box_to_pixels(box: dict[str, Any] | list[Any], img_w: int, img_h: int) -> tuple[int, int, int, int] | None:
    """Convert either normalized dict {nx1..ny2}, pixel dict {x1..y2}, or 4-pt polygon to (x1, y1, x2, y2)."""
    if isinstance(box, dict):
        if all(isinstance(box.get(k), (int, float)) for k in ('nx1', 'ny1', 'nx2', 'ny2')):
            x1 = int(round(box['nx1'] * img_w))
            y1 = int(round(box['ny1'] * img_h))
            x2 = int(round(box['nx2'] * img_w))
            y2 = int(round(box['ny2'] * img_h))
        elif all(isinstance(box.get(k), (int, float)) for k in ('x1', 'y1', 'x2', 'y2')):
            bw = float(box.get('image_width') or img_w)
            bh = float(box.get('image_height') or img_h)
            sx, sy = img_w / max(1.0, bw), img_h / max(1.0, bh)
            x1 = int(round(box['x1'] * sx))
            y1 = int(round(box['y1'] * sy))
            x2 = int(round(box['x2'] * sx))
            y2 = int(round(box['y2'] * sy))
        else:
            return None
    elif isinstance(box, (list, tuple)) and len(box) >= 4 and isinstance(box[0], (list, tuple)):
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        x1, y1, x2, y2 = int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys)))
    else:
        return None

    x1 = max(0, min(img_w - 1, x1))
    y1 = max(0, min(img_h - 1, y1))
    x2 = max(x1 + 1, min(img_w, x2))
    y2 = max(y1 + 1, min(img_h, y2))
    return (x1, y1, x2, y2)


def _box_iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = float(max(0, ix2 - ix1) * max(0, iy2 - iy1))
    if inter <= 0.0:
        return 0.0
    area_a = float(max(1, (a[2] - a[0]) * (a[3] - a[1])))
    area_b = float(max(1, (b[2] - b[0]) * (b[3] - b[1])))
    return inter / max(1.0, area_a + area_b - inter)


def _intersection_over_self(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = float(max(0, ix2 - ix1) * max(0, iy2 - iy1))
    area_a = float(max(1, (a[2] - a[0]) * (a[3] - a[1])))
    return inter / area_a


def _to_box_dict(rect: tuple[int, int, int, int], img_w: int, img_h: int) -> dict[str, Any]:
    x1, y1, x2, y2 = rect
    return {
        'x1': int(x1),
        'y1': int(y1),
        'x2': int(x2),
        'y2': int(y2),
        'nx1': round(x1 / max(1, img_w), 4),
        'ny1': round(y1 / max(1, img_h), 4),
        'nx2': round(x2 / max(1, img_w), 4),
        'ny2': round(y2 / max(1, img_h), 4),
    }


def _detect_security_pattern_score(gray: np.ndarray) -> dict[str, Any]:
    """Detect repetitive fine-grain security backgrounds (guilloche, microprint, hatching) via FFT periodicity."""
    h, w = gray.shape[:2]
    if min(h, w) < 64:
        return {'detected': False, 'periodicity_ratio': 0.0}
    sample = cv2.resize(gray, (256, 256), interpolation=cv2.INTER_AREA).astype(np.float32)
    sample -= float(sample.mean())
    mag = np.abs(np.fft.fftshift(np.fft.fft2(sample)))
    # Mask DC center, outer boundary, and ±8px horizontal/vertical crosshairs (axis-aligned card borders!)
    yy, xx = np.ogrid[:256, :256]
    dist = np.hypot(yy - 128, xx - 128)
    ring = (dist >= 18) & (dist <= 115) & (np.abs(yy - 128) > 8) & (np.abs(xx - 128) > 8)
    vals = mag[ring]
    if vals.size == 0:
        return {'detected': False, 'periodicity_ratio': 0.0}
    med = max(1.0, float(np.median(vals)))
    p999 = float(np.percentile(vals, 99.9))
    ratio = p999 / med
    # Also check texture uniformity across coarse blocks (guilloche covers broad area uniformly)
    block_stds = [
        float(gray[y:y + h // 4, x:x + w // 4].std())
        for y in range(0, h - h // 4 + 1, max(1, h // 4))
        for x in range(0, w - w // 4 + 1, max(1, w // 4))
    ]
    textured_fraction = sum(1 for s in block_stds if s >= 6.0) / max(1.0, float(len(block_stds)))
    detected = ratio >= 12.0 and textured_fraction >= 0.50
    return {
        'detected': bool(detected),
        'periodicity_ratio': round(float(ratio), 3),
        'textured_block_fraction': round(float(textured_fraction), 3),
    }


def _heuristic_portraits_and_stamps(
    bgr: np.ndarray,
) -> tuple[list[tuple[int, int, int, int]], list[tuple[int, int, int, int]], list[tuple[int, int, int, int]]]:
    """Lightweight fallback detector for primary portrait, secondary ghost portrait, and chromatic stamp boxes."""
    h, w = bgr.shape[:2]
    total = float(max(1, h * w))
    ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
    skin = cv2.inRange(ycrcb, (40, 133, 77), (245, 173, 127))
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, k)
    skin = cv2.morphologyEx(skin, cv2.MORPH_CLOSE, k)
    cnts, _ = cv2.findContours(skin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    portraits: list[tuple[int, int, int, int]] = []
    for c in sorted(cnts, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(c)
        if 0.008 * total <= area <= 0.25 * total:
            x, y, bw, bh = cv2.boundingRect(c)
            aspect = bw / max(1.0, float(bh))
            if 0.50 <= aspect <= 1.30:
                portraits.append((int(x), int(y), int(x + bw), int(y + bh)))
            if len(portraits) >= 2:
                break

    # Secondary blue/monochrome ghost portrait heuristic (compact vertical oval on opposite side)
    secondary: list[tuple[int, int, int, int]] = []
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    # Chromatic stamp/ink masks (separate red vs blue/violet so borders never swallow stamps)
    red = cv2.bitwise_or(cv2.inRange(hsv, (0, 80, 45), (14, 255, 255)), cv2.inRange(hsv, (162, 80, 45), (180, 255, 255)))
    blue = cv2.inRange(hsv, (98, 70, 45), (155, 255, 255))
    stamps: list[tuple[int, int, int, int]] = []
    ks = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    for label, mask in (('red', red), ('blue', blue)):
        closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, ks)
        scnts, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for c in scnts:
            area = cv2.contourArea(c)
            if not (0.004 * total <= area <= 0.22 * total):
                continue
            x, y, bw, bh = cv2.boundingRect(c)
            rect = (int(x), int(y), int(x + bw), int(y + bh))
            aspect = bw / max(1.0, float(bh))
            if not (0.35 <= aspect <= 2.6):
                continue
            density = float(cv2.countNonZero(mask[y:y + bh, x:x + bw])) / float(max(1, bw * bh))
            if not (0.04 <= density <= 0.72):
                continue
            # A blue, tall portrait-like region opposite a primary portrait is often a ghost/secondary portrait
            if (
                label == 'blue'
                and portraits
                and 0.55 <= aspect <= 1.15
                and density >= 0.18
                and _box_iou(rect, portraits[0]) < 0.1
                and abs(((rect[0] + rect[2]) * 0.5) - ((portraits[0][0] + portraits[0][2]) * 0.5)) >= w * 0.30
            ):
                secondary.append(rect)
            else:
                stamps.append(rect)

    return portraits[:1], secondary[:1], stamps[:6]


def _resolve_region_map(bgr: np.ndarray, region_context: dict[str, Any] | None) -> dict[str, list[tuple[int, int, int, int]]]:
    """Build normalized region-type dictionary combining caller context with lightweight fallbacks."""
    h, w = bgr.shape[:2]
    ctx = region_context or {}

    def _convert(items):
        out = []
        for it in items or []:
            r = _normalize_box_to_pixels(it, w, h)
            if r:
                out.append(r)
        return out

    portraits = _convert(ctx.get('portrait_regions'))
    secondary = _convert(ctx.get('secondary_portrait_regions'))
    stamps = _convert(ctx.get('stamp_regions'))
    texts = _convert(ctx.get('text_regions'))
    mrz = _convert(ctx.get('mrz_regions'))

    if not portraits or not stamps:
        h_port, h_sec, h_stamps = _heuristic_portraits_and_stamps(bgr)
        if not portraits:
            portraits = h_port
        if not secondary:
            secondary = h_sec
        if not stamps:
            # Exclude heuristic stamps that overlap a known portrait box
            stamps = [s for s in h_stamps if all(_box_iou(s, p) < 0.25 for p in portraits)]

    return {
        'PORTRAIT': portraits,
        'SECONDARY_PORTRAIT': secondary,
        'STAMP_OR_INK': stamps,
        'TEXT': texts,
        'MRZ': mrz,
    }


def classify_box_region_type(
    rect: tuple[int, int, int, int],
    region_map: dict[str, list[tuple[int, int, int, int]]],
    img_w: int,
    img_h: int,
    *,
    security_pattern_present: bool = False,
) -> str:
    """Classify an arbitrary pixel bounding box against known document regions or mark UNKNOWN."""
    x1, y1, x2, y2 = rect
    best_type = ''
    best_ov = 0.0
    for rtype in ('PORTRAIT', 'SECONDARY_PORTRAIT', 'MRZ', 'STAMP_OR_INK', 'TEXT'):
        for ref in region_map.get(rtype, []):
            ov = max(_box_iou(rect, ref), _intersection_over_self(rect, ref) * 0.85)
            if ov > best_ov:
                best_ov = ov
                best_type = rtype
    if best_ov >= 0.30:
        return best_type

    # Document edge / corner band check (outer 5% frame)
    margin_x, margin_y = int(img_w * 0.05), int(img_h * 0.05)
    if x1 <= margin_x or y1 <= margin_y or x2 >= img_w - margin_x or y2 >= img_h - margin_y:
        area_ratio = ((x2 - x1) * (y2 - y1)) / float(max(1, img_w * img_h))
        if area_ratio <= 0.18:
            return 'DOCUMENT_EDGE_CORNER'

    if security_pattern_present:
        return 'SECURITY_PATTERN'
    return 'UNKNOWN'


def _estimate_jpeg_blockiness(gray: np.ndarray) -> float:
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
    return round(float(((boundary_h / max(1e-3, interior_h)) + (boundary_v / max(1e-3, interior_v))) * 0.5), 4)


def _detect_creases_and_folds(gray: np.ndarray) -> dict[str, Any]:
    h, w = gray.shape[:2]
    mx, my = max(6, int(w * 0.05)), max(6, int(h * 0.05))
    inner = gray[my:h - my, mx:w - mx]
    ih, iw = inner.shape[:2]
    if ih < 40 or iw < 40:
        return {'detected': False, 'severity': 'NONE', 'line_count': 0, 'diagonal_count': 0, 'max_length_ratio': 0.0, 'note': 'Image too small for crease check.'}

    smooth = cv2.GaussianBlur(inner, (5, 5), 0)
    k_long = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    ridge = cv2.max(cv2.morphologyEx(smooth, cv2.MORPH_BLACKHAT, k_long), cv2.morphologyEx(smooth, cv2.MORPH_TOPHAT, k_long))
    thresh_val = max(24.0, float(np.percentile(ridge, 96.5)))
    binary = (ridge >= thresh_val).astype(np.uint8) * 255
    edges = cv2.Canny(binary, 40, 120)

    min_len = max(40, int(min(ih, iw) * 0.24))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180.0, threshold=max(35, min_len // 2), minLineLength=min_len, maxLineGap=14)

    diagonal_count = 0
    line_count = 0
    max_ratio = 0.0
    if lines is not None:
        diag_norm = float(np.hypot(ih, iw))
        for seg in lines:
            x1, y1, x2, y2 = np.asarray(seg).reshape(4)
            length = float(np.hypot(x2 - x1, y2 - y1))
            angle = abs(float(np.degrees(np.arctan2(y2 - y1, x2 - x1))))
            if angle > 90.0:
                angle = 180.0 - angle
            is_diag = 6.0 <= angle <= 84.0
            near_edge = (min(x1, x2) < iw * 0.04 and max(x1, x2) < iw * 0.08) or (min(y1, y2) < ih * 0.04 and max(y1, y2) < ih * 0.08)
            if near_edge:
                continue
            mid_x, mid_y = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            rad = np.arctan2(y2 - y1, x2 - x1) + np.pi * 0.5
            ox, oy = int(round(np.cos(rad) * 8)), int(round(np.sin(rad) * 8))
            px1, py1 = int(np.clip(round(mid_x + ox), 0, iw - 1)), int(np.clip(round(mid_y + oy), 0, ih - 1))
            px2, py2 = int(np.clip(round(mid_x - ox), 0, iw - 1)), int(np.clip(round(mid_y - oy), 0, ih - 1))
            pmx, pmy = int(np.clip(round(mid_x), 0, iw - 1)), int(np.clip(round(mid_y), 0, ih - 1))
            side_mean = 0.5 * (float(smooth[py1, px1]) + float(smooth[py2, px2]))
            if abs(float(smooth[pmy, pmx]) - side_mean) >= 5.0 or abs(float(smooth[py1, px1]) - float(smooth[py2, px2])) >= 7.0 or is_diag:
                line_count += 1
                if is_diag:
                    diagonal_count += 1
                max_ratio = max(max_ratio, length / max(1.0, diag_norm))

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
            f'Detected {line_count} long interior linear ridge/fold candidate(s) ({diagonal_count} diagonal).'
            if detected
            else 'No prominent interior fold or crease lines detected.'
        ),
    }


def _detect_tears_and_missing_regions(gray: np.ndarray) -> dict[str, Any]:
    h, w = gray.shape[:2]
    total_area = float(max(1, h * w))
    border_pixels = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    bg_med = float(np.median(border_pixels))
    is_light_bg = bg_med >= 220.0
    is_dark_bg = bg_med <= 35.0

    solidity = 1.0
    corner_void_ratio = 0.0
    irregular_cutouts = 0
    poly_vertices = 4

    if is_light_bg or is_dark_bg:
        doc_mask = (gray < min(244, bg_med - 10)).astype(np.uint8) * 255 if is_light_bg else (gray > max(12, bg_med + 10)).astype(np.uint8) * 255
        doc_mask = cv2.morphologyEx(doc_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7)))
        contours, _ = cv2.findContours(doc_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest = max(contours, key=cv2.contourArea)
            area = float(cv2.contourArea(largest))
            if 0.20 * total_area <= area <= 0.995 * total_area:
                hull = cv2.convexHull(largest)
                hull_area = float(cv2.contourArea(hull))
                solidity = area / max(1.0, hull_area)
                poly_vertices = len(cv2.approxPolyDP(hull, 0.015 * cv2.arcLength(hull, True), True))
                if hull_area > 0:
                    defects_mask = np.zeros_like(doc_mask)
                    cv2.drawContours(defects_mask, [hull], -1, 255, thickness=-1)
                    cv2.drawContours(defects_mask, [largest], -1, 0, thickness=-1)
                    for dc in cv2.findContours(defects_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
                        if cv2.contourArea(dc) >= 0.008 * total_area:
                            irregular_cutouts += 1
                _, _, bw, bh = cv2.boundingRect(largest)
                corner_void_ratio = max(0.0, 1.0 - (area / max(1.0, float(bw * bh))))

    extreme_mask = ((gray >= 253) | (gray <= 2)).astype(np.uint8) * 255
    mx, my = max(4, int(w * 0.06)), max(4, int(h * 0.06))
    inner_ext = extreme_mask[my:h - my, mx:w - mx]
    inner_void_ratio = float(cv2.countNonZero(inner_ext)) / float(max(1, inner_ext.size))
    diagonal_corner_tear = poly_vertices >= 5 and corner_void_ratio >= 0.02

    detected = solidity < 0.94 or irregular_cutouts >= 1 or corner_void_ratio > 0.14 or inner_void_ratio > 0.18 or diagonal_corner_tear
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
            f'Boundary solidity={solidity:.3f}, hull vertices={poly_vertices}, cutouts={irregular_cutouts}, corner void ratio={corner_void_ratio:.3f}.'
            if detected
            else 'No prominent tears or missing document boundary regions detected.'
        ),
    }


def _detect_region_aware_stains(
    bgr: np.ndarray,
    region_map: dict[str, list[tuple[int, int, int, int]]],
    security_pattern: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Detect diffuse discoloration patches while NEVER mislabeling portraits, stamps, text, MRZ, or security patterns as stains."""
    h, w = bgr.shape[:2]
    total_area = float(max(1, h * w))
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)

    lab_bg = cv2.GaussianBlur(lab, (41, 41), 0)
    l_med, a_med, b_med = float(np.median(lab_bg[:, :, 0])), float(np.median(lab_bg[:, :, 1])), float(np.median(lab_bg[:, :, 2]))
    delta_e = np.sqrt((lab_bg[:, :, 0] - l_med) ** 2 * 0.45 + (lab_bg[:, :, 1] - a_med) ** 2 + (lab_bg[:, :, 2] - b_med) ** 2)

    # Exclude known legitimate document feature boxes from stain candidate mask
    legit_mask = np.zeros((h, w), dtype=np.uint8)
    for rtype in ('PORTRAIT', 'SECONDARY_PORTRAIT', 'STAMP_OR_INK', 'MRZ'):
        for x1, y1, x2, y2 in region_map.get(rtype, []):
            cv2.rectangle(legit_mask, (x1, y1), (x2, y2), 255, thickness=-1)

    sat = hsv[:, :, 1]
    candidate_mask = ((delta_e >= 22.0) & (sat >= 24) & (sat <= 190) & (legit_mask == 0)).astype(np.uint8) * 255
    candidate_mask = cv2.morphologyEx(candidate_mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))

    cnts, _ = cv2.findContours(candidate_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    stain_patches: list[dict[str, Any]] = []
    excluded_colored_regions = 0
    stain_area = 0.0

    for c in cnts:
        area = float(cv2.contourArea(c))
        if not (0.005 * total_area <= area <= 0.35 * total_area):
            continue
        x, y, bw, bh = cv2.boundingRect(c)
        rect = (int(x), int(y), int(x + bw), int(y + bh))
        # Distinguish diffuse stains from sharp high-frequency colored ink/security artwork
        crop_gray = cv2.cvtColor(bgr[y:y + bh, x:x + bw], cv2.COLOR_BGR2GRAY)
        edge_density = float(np.mean(cv2.Canny(crop_gray, 60, 150) > 0))
        if edge_density >= 0.14 or security_pattern.get('detected'):
            excluded_colored_regions += 1
            continue
        mean_de = float(delta_e[y:y + bh, x:x + bw].mean())
        mean_sat = float(sat[y:y + bh, x:x + bw].mean())
        stain_area += area
        stain_patches.append(
            {
                'region_type': 'PAPER_BACKGROUND',
                'observed_characteristic': 'Diffuse chromatic/luminance discoloration',
                'measurement': {
                    'area_ratio': round(area / total_area, 4),
                    'mean_delta_e': round(mean_de, 2),
                    'mean_saturation': round(mean_sat, 2),
                    'edge_density': round(edge_density, 4),
                },
                'severity': 'MODERATE' if (area / total_area) >= 0.04 or mean_de >= 34.0 else 'LOW',
                'explanation': (
                    'Broad, soft-edged discoloration differs from surrounding paper without overlapping known '
                    'portraits, stamps, MRZ, or periodic security patterns. May indicate liquid/age staining or shadow.'
                ),
                'manual_inspection_required': True,
                'box': _to_box_dict(rect, w, h),
            }
        )

    area_ratio = stain_area / total_area
    if area_ratio >= 0.05 or len(stain_patches) >= 3:
        severity, detected = 'MODERATE', True
    elif len(stain_patches) >= 1:
        severity, detected = 'LOW', True
    else:
        severity, detected = 'NONE', False

    summary = {
        'detected': detected,
        'severity': severity,
        'patch_count': len(stain_patches),
        'affected_area_ratio': round(float(area_ratio), 4),
        'excluded_colored_or_pattern_regions': int(excluded_colored_regions),
        'note': (
            f'Identified {len(stain_patches)} diffuse stain/discoloration candidate(s) ({area_ratio * 100:.1f}% of page); '
            f'excluded {excluded_colored_regions} sharp colored/security-pattern region(s).'
            if detected
            else f'No diffuse stain patches detected (excluded {excluded_colored_regions} legitimate colored/pattern region(s)).'
        ),
    }
    return summary, stain_patches


def _assess_blur_and_quality(gray: np.ndarray) -> dict[str, Any]:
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
    h, w = gray.shape[:2]
    grid_means = [
        float(gray[int(r * h / 4):int((r + 1) * h / 4), int(c * w / 4):int((c + 1) * w / 4)].mean())
        for r in range(4)
        for c in range(4)
    ]
    lum_spread = (max(grid_means) - min(grid_means)) if grid_means else 0.0
    glare_ratio = float(np.mean(gray >= 250))

    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 50, 150)
    cnts, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    perspective_skew_deg = 0.0
    trapezoid_ratio = 0.0
    if cnts:
        largest = max(cnts, key=cv2.contourArea)
        if cv2.contourArea(largest) >= 0.20 * float(h * w):
            approx = cv2.approxPolyDP(largest, 0.02 * cv2.arcLength(largest, True), True)
            if len(approx) == 4:
                pts = approx.reshape(4, 2).astype(np.float32)
                s, d = pts.sum(axis=1), np.diff(pts, axis=1).reshape(-1)
                tl, br, tr, bl = pts[np.argmin(s)], pts[np.argmax(s)], pts[np.argmin(d)], pts[np.argmax(d)]
                top_l, bot_l = float(np.linalg.norm(tr - tl)), float(np.linalg.norm(br - bl))
                left_l, right_l = float(np.linalg.norm(bl - tl)), float(np.linalg.norm(br - tr))
                trapezoid_ratio = max(
                    abs(top_l - bot_l) / max(1.0, max(top_l, bot_l)),
                    abs(left_l - right_l) / max(1.0, max(left_l, right_l)),
                )
                top_ang = abs(float(np.degrees(np.arctan2(tr[1] - tl[1], tr[0] - tl[0]))))
                perspective_skew_deg = min(top_ang, abs(180.0 - top_ang))

    uneven_illum = lum_spread >= 55.0
    skew_detected = perspective_skew_deg >= 4.0 or trapezoid_ratio >= 0.08
    overexposed = glare_ratio >= 0.12
    limitations = []
    if uneven_illum:
        limitations.append(f'Uneven illumination or shadow gradient across page (luminance spread={lum_spread:.1f}).')
    if overexposed:
        limitations.append(f'Significant overexposed/glare area ({glare_ratio * 100:.1f}% near-white pixels).')
    if skew_detected:
        limitations.append(f'Perspective distortion / skew detected (angle={perspective_skew_deg:.1f} deg, trapezoid asymmetry={trapezoid_ratio:.2f}).')

    return {
        'uneven_illumination': uneven_illum,
        'luminance_spread': round(float(lum_spread), 2),
        'overexposed': overexposed,
        'glare_pixel_ratio': round(float(glare_ratio), 4),
        'perspective_distortion_detected': skew_detected,
        'perspective_skew_deg': round(float(perspective_skew_deg), 2),
        'trapezoid_asymmetry': round(float(trapezoid_ratio), 4),
        'limitations': limitations,
    }


def assess_physical_damage_and_quality(
    image_rgb: np.ndarray,
    *,
    region_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run region-aware physical-damage & image-quality checks strictly separate from TruFor scores."""
    bgr = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]

    region_map = _resolve_region_map(bgr, region_context)
    security_pattern = _detect_security_pattern_score(gray)
    creases = _detect_creases_and_folds(gray)
    tears = _detect_tears_and_missing_regions(gray)
    stains, stain_assessments = _detect_region_aware_stains(bgr, region_map, security_pattern)
    quality = _assess_blur_and_quality(gray)
    geometry = _assess_perspective_and_illumination(gray)

    region_assessments: list[dict[str, Any]] = []

    # Document identified structural regions honestly (never flagging color alone as damage)
    for rtype, label_desc in (
        ('PORTRAIT', 'Primary portrait / photo region'),
        ('SECONDARY_PORTRAIT', 'Secondary / ghost portrait region'),
        ('STAMP_OR_INK', 'Chromatic stamp, seal, or handwritten ink region'),
        ('MRZ', 'Machine-Readable Zone (MRZ) band'),
    ):
        for rect in region_map.get(rtype, []):
            x1, y1, x2, y2 = rect
            crop = gray[y1:y2, x1:x2]
            lap = round(float(cv2.Laplacian(crop, cv2.CV_64F).var()), 2) if crop.size else 0.0
            region_assessments.append(
                {
                    'region_type': rtype,
                    'observed_characteristic': label_desc,
                    'measurement': {
                        'area_ratio': round(((x2 - x1) * (y2 - y1)) / float(max(1, h * w)), 4),
                        'local_sharpness_laplacian': lap,
                    },
                    'severity': 'NONE',
                    'explanation': (
                        f'Identified as {rtype} region and excluded from stain discoloration alerts. '
                        'Note: printed laminates, faces, and ink naturally differ from background paper color.'
                    ),
                    'manual_inspection_required': rtype in {'PORTRAIT', 'STAMP_OR_INK', 'MRZ'},
                    'box': _to_box_dict(rect, w, h),
                }
            )

    if region_map.get('TEXT'):
        region_assessments.append(
            {
                'region_type': 'TEXT',
                'observed_characteristic': f'{len(region_map["TEXT"])} OCR text line region(s)',
                'measurement': {'line_count': len(region_map['TEXT'])},
                'severity': 'NONE',
                'explanation': 'Known OCR text lines tracked to avoid mistaking dense ink for stains or tears.',
                'manual_inspection_required': False,
                'box': None,
            }
        )

    if security_pattern['detected']:
        region_assessments.append(
            {
                'region_type': 'SECURITY_PATTERN',
                'observed_characteristic': 'Periodic high-frequency security background / microprint pattern',
                'measurement': {
                    'fft_periodicity_ratio': security_pattern['periodicity_ratio'],
                    'textured_block_fraction': security_pattern['textured_block_fraction'],
                },
                'severity': 'NONE',
                'explanation': (
                    'Global FFT periodicity indicates repeating guilloche/security artwork. '
                    'Excluded from stain classification; repeating textures can still confuse neural models.'
                ),
                'manual_inspection_required': False,
                'box': None,
            }
        )

    if creases['detected']:
        region_assessments.append(
            {
                'region_type': 'PAPER_BACKGROUND',
                'observed_characteristic': 'Crease / fold ridge candidates',
                'measurement': {
                    'line_count': creases['line_count'],
                    'diagonal_count': creases['diagonal_count'],
                    'max_length_ratio': creases['max_length_ratio'],
                },
                'severity': creases['severity'],
                'explanation': creases['note'] + ' Physical folds cast linear shading gradients that can elevate AI anomaly maps.',
                'manual_inspection_required': True,
                'box': None,
            }
        )

    if tears['detected']:
        region_assessments.append(
            {
                'region_type': 'DOCUMENT_EDGE_CORNER',
                'observed_characteristic': 'Tear / missing boundary region cue',
                'measurement': {
                    'contour_solidity': tears['contour_solidity'],
                    'hull_vertices': tears['hull_vertices'],
                    'irregular_cutouts': tears['irregular_cutouts'],
                    'corner_void_ratio': tears['corner_void_ratio'],
                },
                'severity': tears['severity'],
                'explanation': tears['note'] + ' Damaged borders indicate physical wear or cropping rather than proof of forgery.',
                'manual_inspection_required': True,
                'box': None,
            }
        )

    region_assessments.extend(stain_assessments)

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
    has_significant = any(o['severity'] == 'SIGNIFICANT' for o in observations)
    has_moderate = any(o['severity'] in {'MODERATE', 'SIGNIFICANT'} for o in observations)
    overall_damage = 'SIGNIFICANT' if has_significant else ('MODERATE' if has_moderate else ('LOW' if observations else 'NONE'))

    return {
        'overall_damage_level': overall_damage,
        'damage_detected': bool(observations),
        'observations': observations,
        'region_assessments': region_assessments,
        'known_regions_summary': {k: len(v) for k, v in region_map.items()},
        'security_pattern': security_pattern,
        'image_quality_limitations': limitations,
        'details': {
            'creases_and_folds': creases,
            'tears_and_missing_regions': tears,
            'stains_and_discoloration': stains,
            'blur_and_quality': quality,
            'perspective_and_illumination': geometry,
        },
        'region_map': region_map,  # Internal use by summarize_reliability_and_recommendation; popped before serialization
        'disclaimer': (
            'Physical damage and image-quality indicators are strictly separate from TruFor AI manipulation scores. '
            'Colored stamps, portraits, secondary ghost photos, and security patterns are excluded from stain alerts. '
            'Neither damage detection nor a clean scan proves authenticity or forgery.'
        ),
    }


def summarize_reliability_and_recommendation(
    *,
    manipulation_score: float | None,
    reliability_map: np.ndarray | None,
    regions: list[dict[str, Any]],
    physical_damage: dict[str, Any],
    anomaly_threshold: float = 0.50,
    image_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Produce structured reliability limitations (reason, region, measurement, explanation, impact) + review guidance."""
    region_map = physical_damage.pop('region_map', {}) or {}
    img_w, img_h = image_size or tuple(physical_damage.get('details', {}).get('blur_and_quality', {}).get('resolution') or [1, 1])
    sec_present = bool(physical_damage.get('security_pattern', {}).get('detected'))

    # Annotate every AI region with its resolved document region_type (or UNKNOWN)
    for reg in regions:
        rect = _normalize_box_to_pixels(reg, img_w, img_h)
        if rect:
            reg['region_type'] = classify_box_region_type(rect, region_map, img_w, img_h, security_pattern_present=sec_present)
        else:
            reg['region_type'] = 'UNKNOWN'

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
        mean_r, min_r = float(rm.mean()), float(rm.min())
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

    # Structured reliability limitations — zero invented metrics!
    d = physical_damage.get('details') or {}
    q = d.get('blur_and_quality') or {}
    g = d.get('perspective_and_illumination') or {}
    c = d.get('creases_and_folds') or {}
    t = d.get('tears_and_missing_regions') or {}
    s = d.get('stains_and_discoloration') or {}
    reliability_limitations: list[dict[str, Any]] = []

    if g.get('overexposed'):
        reliability_limitations.append({
            'reason': 'OVEREXPOSURE',
            'affected_region': 'FULL_PAGE',
            'supporting_measurement': {'glare_pixel_ratio': g.get('glare_pixel_ratio')},
            'explanation': f"{float(g.get('glare_pixel_ratio') or 0) * 100:.1f}% of pixels are near-white clipped glare.",
            'impact_on_interpretation': 'Clipped highlights erase noise-fingerprint traces and reduce localization trustworthiness.',
        })
    if q.get('blur_level') in {'BLURRY', 'MODERATELY_SOFT'}:
        reliability_limitations.append({
            'reason': 'BLUR',
            'affected_region': 'FULL_PAGE',
            'supporting_measurement': {'laplacian_variance': q.get('laplacian_variance'), 'blur_level': q.get('blur_level')},
            'explanation': f"Image sharpness is {q.get('blur_level')} (Laplacian variance={q.get('laplacian_variance')}).",
            'impact_on_interpretation': 'Motion/focus blur suppresses high-frequency splicing and Noiseprint++ traces.',
        })
    if float(q.get('jpeg_blockiness_ratio') or 1.0) >= 1.28:
        reliability_limitations.append({
            'reason': 'COMPRESSION',
            'affected_region': 'FULL_PAGE',
            'supporting_measurement': {'jpeg_blockiness_ratio': q.get('jpeg_blockiness_ratio')},
            'explanation': f"Elevated 8x8 JPEG blockiness ratio ({q.get('jpeg_blockiness_ratio')}).",
            'impact_on_interpretation': 'Heavy lossy compression alters noise consistency and increases false-positive/false-negative risk.',
        })
    res = q.get('resolution') or [img_w, img_h]
    if min(res) < 400:
        reliability_limitations.append({
            'reason': 'LOW_RESOLUTION',
            'affected_region': 'FULL_PAGE',
            'supporting_measurement': {'width': res[0], 'height': res[1]},
            'explanation': f'Input resolution is {res[0]}x{res[1]} px (below 400 px minimum edge recommendation).',
            'impact_on_interpretation': 'Fine text edits, microprint breaks, and small portrait boundaries may be missed.',
        })
    if g.get('uneven_illumination') or g.get('perspective_distortion_detected'):
        reliability_limitations.append({
            'reason': 'UNEVEN_ILLUMINATION',
            'affected_region': 'FULL_PAGE',
            'supporting_measurement': {
                'luminance_spread': g.get('luminance_spread'),
                'perspective_skew_deg': g.get('perspective_skew_deg'),
                'trapezoid_asymmetry': g.get('trapezoid_asymmetry'),
            },
            'explanation': 'Significant shadow/glare luminance gradient or angled perspective capture detected.',
            'impact_on_interpretation': 'Lighting transitions and perspective resampling can trigger attention in neural forgery maps.',
        })
    if c.get('detected') or t.get('detected') or s.get('detected'):
        affected = 'DOCUMENT_EDGE_CORNER' if (t.get('detected') and not c.get('detected') and not s.get('detected')) else 'PAPER_BACKGROUND'
        reliability_limitations.append({
            'reason': 'PHYSICAL_DAMAGE',
            'affected_region': affected,
            'supporting_measurement': {
                'crease_lines': c.get('line_count', 0),
                'tear_solidity': t.get('contour_solidity', 1.0),
                'stain_patches': s.get('patch_count', 0),
            },
            'explanation': f"Physical wear detected (overall level: {physical_damage.get('overall_damage_level')}).",
            'impact_on_interpretation': 'Folds, tears, and stains disrupt camera/paper noise regularity and can mimic tampering traces.',
        })
    for reg in regions:
        if reg.get('mean_reliability') is not None and float(reg['mean_reliability']) < 0.72:
            reliability_limitations.append({
                'reason': 'INSUFFICIENT_IMAGE_QUALITY',
                'affected_region': reg.get('region_type', 'UNKNOWN'),
                'supporting_measurement': {
                    'region_mean_reliability': reg.get('mean_reliability'),
                    'region_peak_probability': reg.get('peak_probability'),
                },
                'explanation': (
                    f"TruFor reliability is reduced inside flagged {reg.get('region_type', 'UNKNOWN')} region "
                    f"(mean reliability={reg.get('mean_reliability')})."
                ),
                'impact_on_interpretation': 'Model localization inside this specific region is uncertain and must not be treated as conclusive.',
            })

    score_high = manipulation_score is not None and manipulation_score >= anomaly_threshold
    has_regions = len(regions) > 0
    has_damage = physical_damage.get('damage_detected', False)
    has_limits = bool(reliability_limitations)
    portrait_highlighted = any(r.get('region_type') in {'PORTRAIT', 'SECONDARY_PORTRAIT'} for r in regions)

    if (score_high or has_regions) and (has_damage or has_limits):
        rec_code = 'MANUAL_REVIEW_DAMAGE_OR_QUALITY_CAUTION'
        rec_text = (
            'Manual officer review required: TruFor highlighted region(s) alongside physical damage or '
            'reliability limitations. Physical wear, glare, or compression can influence model attention '
            'and cannot be distinguished from digital manipulation automatically.'
        )
    elif portrait_highlighted:
        rec_code = 'MANUAL_REVIEW_PORTRAIT_ATTENTION'
        rec_text = (
            'Manual officer review recommended: TruFor highlighted a portrait region. '
            'A highlighted portrait is a model attention output — NOT proof of portrait replacement. '
            'Inspect original photo edges, laminate continuity, and corroborating forensic checks.'
        )
    elif score_high or has_regions:
        rec_code = 'MANUAL_REVIEW_HIGH_PRIORITY'
        rec_text = (
            'Manual officer review recommended: TruFor highlighted potential anomaly region(s). '
            'Verify against metadata, copy-move, OCR/MRZ consistency, and the physical document.'
        )
    elif has_damage:
        rec_code = 'MANUAL_REVIEW_PHYSICAL_DAMAGE'
        rec_text = (
            'Manual review recommended due to physical document damage. '
            'A low TruFor score does not confirm authenticity.'
        )
    else:
        rec_code = 'STANDARD_OFFICER_REVIEW'
        rec_text = (
            'No strong AI manipulation attention or major physical damage detected. '
            'Final authenticity determination remains subject to human review.'
        )

    return {
        'model_reliability': rel_summary,
        'reliability_limitations': reliability_limitations,
        'manual_review_recommendation': {
            'code': rec_code,
            'message': rec_text,
            'requires_human_decision': True,
        },
        'interpretation_notice': [
            'Highlighted regions are model attention/evidence outputs from TruFor, not confirmed forgeries.',
            'A highlighted portrait region does NOT prove portrait replacement.',
            'The raw TruFor model score is an uncalibrated neural output in [0, 1], NOT a calibrated fraud probability.',
            'Physical damage, blur, compression, glare, and security backgrounds can influence model output.',
            'Final decisions always require human officer review.',
        ],
        'score_calibration_notice': (
            'Raw TruFor score is an uncalibrated neural network output in [0, 1], '
            'NOT a calibrated probability of fraud.'
        ),
    }
