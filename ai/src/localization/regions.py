"""Region-level localization extractor from pixel-level manipulation probability maps."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def extract_anomaly_regions(
    prob_map: np.ndarray,
    *,
    reliability_map: np.ndarray | None = None,
    threshold: float = 0.50,
    min_area_ratio: float = 0.002,
    max_regions: int = 10,
    page: int = 1,
    original_size: tuple[int, int] | None = None,
) -> list[dict[str, Any]]:
    """Extract connected anomalous regions with pixel & normalized bounding boxes.

    Coordinates are scaled to original_size (width, height) when provided so overlays
    align accurately with the source image or rendered PDF page.
    """
    if prob_map is None or prob_map.ndim != 2:
        return []

    h, w = prob_map.shape[:2]
    target_w, target_h = original_size if original_size else (w, h)
    sx = float(target_w) / float(max(1, w))
    sy = float(target_h) / float(max(1, h))

    binary = (prob_map >= float(threshold)).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = float(h * w) * float(min_area_ratio)
    regions: list[dict[str, Any]] = []

    for cnt in contours:
        area = float(cv2.contourArea(cnt))
        if area < min_area:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        region_prob = prob_map[y:y + bh, x:x + bw]
        mask_crop = np.zeros((bh, bw), dtype=np.uint8)
        cv2.drawContours(mask_crop, [cnt - np.array([[[x, y]]])], -1, 255, thickness=-1)
        inside = mask_crop > 0
        mean_p = float(region_prob[inside].mean()) if inside.any() else float(region_prob.mean())
        peak_p = float(region_prob[inside].max()) if inside.any() else float(region_prob.max())

        mean_rel = None
        if reliability_map is not None and reliability_map.shape == prob_map.shape:
            rel_crop = reliability_map[y:y + bh, x:x + bw]
            mean_rel = round(float(rel_crop[inside].mean()) if inside.any() else float(rel_crop.mean()), 4)

        ox1 = max(0, int(round(x * sx)))
        oy1 = max(0, int(round(y * sy)))
        ox2 = min(target_w, int(round((x + bw) * sx)))
        oy2 = min(target_h, int(round((y + bh) * sy)))

        regions.append(
            {
                'page': int(page),
                'image_width': int(target_w),
                'image_height': int(target_h),
                'x1': ox1,
                'y1': oy1,
                'x2': ox2,
                'y2': oy2,
                'nx1': round(ox1 / max(1, target_w), 4),
                'ny1': round(oy1 / max(1, target_h), 4),
                'nx2': round(ox2 / max(1, target_w), 4),
                'ny2': round(oy2 / max(1, target_h), 4),
                'area_ratio': round(area / float(max(1, h * w)), 4),
                'mean_probability': round(mean_p, 4),
                'peak_probability': round(peak_p, 4),
                'mean_reliability': mean_rel,
            }
        )

    regions.sort(key=lambda r: (r['peak_probability'], r['area_ratio']), reverse=True)
    for idx, reg in enumerate(regions[:max_regions], start=1):
        reg['label'] = f'AI Region {idx} ({reg["peak_probability"]:.2f})'
    return regions[:max_regions]
