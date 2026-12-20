"""Genuine quantitative evaluation helpers against binary ground-truth masks."""

from __future__ import annotations

import numpy as np


def compute_pixel_metrics(pred_prob: np.ndarray, gt_mask: np.ndarray, threshold: float = 0.5) -> dict[str, float]:
    """Compute IoU, F1, precision, and recall given real ground-truth binary mask (1 = forged)."""
    pred = (np.asarray(pred_prob, dtype=np.float32) >= float(threshold))
    gt = np.asarray(gt_mask) > 0
    if pred.shape != gt.shape:
        raise ValueError(f'Shape mismatch between prediction {pred.shape} and ground truth {gt.shape}.')

    tp = float(np.logical_and(pred, gt).sum())
    fp = float(np.logical_and(pred, ~gt).sum())
    fn = float(np.logical_and(~pred, gt).sum())

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    iou = tp / (tp + fp + fn) if (tp + fp + fn) > 0 else 0.0
    return {
        'precision': round(precision, 4),
        'recall': round(recall, 4),
        'f1': round(f1, 4),
        'iou': round(iou, 4),
    }
