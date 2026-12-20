"""Visualization helpers for AI manipulation localization and reliability maps."""

from __future__ import annotations

import cv2
import numpy as np


def _normalize_to_u8(prob_map: np.ndarray) -> np.ndarray:
    clipped = np.clip(np.asarray(prob_map, dtype=np.float32), 0.0, 1.0)
    return (clipped * 255.0).round().astype(np.uint8)


def render_localization_heatmap(
    prob_map: np.ndarray,
    *,
    target_size: tuple[int, int] | None = None,
    regions: list[dict] | None = None,
) -> np.ndarray:
    """Render a [0,1] manipulation probability map as a BGR uint8 Inferno heatmap."""
    u8 = _normalize_to_u8(prob_map)
    if target_size and (u8.shape[1], u8.shape[0]) != target_size:
        u8 = cv2.resize(u8, target_size, interpolation=cv2.INTER_LINEAR)
    heatmap = cv2.applyColorMap(u8, cv2.COLORMAP_INFERNO)
    if regions:
        for reg in regions:
            x1, y1, x2, y2 = int(reg['x1']), int(reg['y1']), int(reg['x2']), int(reg['y2'])
            cv2.rectangle(heatmap, (x1, y1), (x2, y2), (0, 240, 255), 2)
    return heatmap


def render_reliability_heatmap(
    reliability_map: np.ndarray,
    *,
    target_size: tuple[int, int] | None = None,
) -> np.ndarray:
    """Render a [0,1] reliability map (bright = higher trust in localization) as BGR uint8 Viridis."""
    u8 = _normalize_to_u8(reliability_map)
    if target_size and (u8.shape[1], u8.shape[0]) != target_size:
        u8 = cv2.resize(u8, target_size, interpolation=cv2.INTER_LINEAR)
    return cv2.applyColorMap(u8, cv2.COLORMAP_VIRIDIS)


def render_overlay_blend(
    image_rgb: np.ndarray,
    prob_map: np.ndarray,
    *,
    alpha: float = 0.45,
) -> np.ndarray:
    """Blend manipulation heatmap softly over the original RGB image for visual inspection."""
    h, w = image_rgb.shape[:2]
    heat = render_localization_heatmap(prob_map, target_size=(w, h))
    bgr = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)
    return cv2.addWeighted(bgr, 1.0 - alpha, heat, alpha, 0.0)
