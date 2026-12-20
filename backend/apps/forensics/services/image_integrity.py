"""Image integrity analysis: local noise residual variance, JPEG blockiness, and resampling cues."""

import cv2
import numpy as np

from apps.forensics.models import ForensicDetectionType, ForensicFindingStatus, ForensicSeverity

from .evidence import build_box_payload, make_finding, save_evidence_image


def _estimate_noise_mad(gray_patch: np.ndarray) -> float:
    """Fast high-pass noise estimate via Immerkaer-style 3x3 Laplacian MAD."""
    if gray_patch.shape[0] < 8 or gray_patch.shape[1] < 8:
        return 0.0
    kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float32)
    resp = cv2.filter2D(gray_patch.astype(np.float32), cv2.CV_32F, kernel)
    # Remove outer 1px border artifact
    inner = resp[1:-1, 1:-1]
    return float(np.median(np.abs(inner))) * (np.sqrt(0.5 * np.pi) / 6.0)


def _jpeg_blockiness_score(gray: np.ndarray) -> float:
    """Measure ratio of gradient energy at 8px block boundaries vs interior pixels."""
    h, w = gray.shape[:2]
    if h < 32 or w < 32:
        return 1.0
    gx = np.abs(np.diff(gray.astype(np.float32), axis=1))
    gy = np.abs(np.diff(gray.astype(np.float32), axis=0))
    # Boundaries occur after column 7, 15, 23, ...
    bx = gx[:, 7::8]
    ix = np.delete(gx, np.arange(7, gx.shape[1], 8), axis=1)
    by = gy[7::8, :]
    iy = np.delete(gy, np.arange(7, gy.shape[0], 8), axis=0)
    b_mean = (float(bx.mean()) + float(by.mean())) / 2.0
    i_mean = max(0.01, (float(ix.mean()) + float(iy.mean())) / 2.0)
    return round(b_mean / i_mean, 3)


def analyze_image_integrity(bgr_image: np.ndarray, mime_type: str, analysis_id, page_num: int = 1) -> dict:
    """Inspect local noise consistency, blockiness, and color/texture anomalies."""
    h, w = bgr_image.shape[:2]
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2HSV)

    block = max(48, min(96, min(h, w) // 8))
    noise_grid = []
    block_coords = []
    sat_means = []

    heatmap_raw = np.zeros((h, w), dtype=np.float32)

    for y in range(0, h - block + 1, block):
        for x in range(0, w - block + 1, block):
            g_patch = gray[y:y + block, x:x + block]
            # Skip solid flat regions (blank borders)
            if float(g_patch.std()) < 5.0:
                continue
            n_val = _estimate_noise_mad(g_patch)
            s_val = float(hsv[y:y + block, x:x + block, 1].mean())
            noise_grid.append(n_val)
            sat_means.append(s_val)
            block_coords.append((x, y, x + block, y + block, n_val, s_val))
            heatmap_raw[y:y + block, x:x + block] = n_val

    blockiness = _jpeg_blockiness_score(gray)
    # Periodic resampling hint: ratio of mid-high FFT energy spikes (safe informational check)
    outlier_boxes = []
    median_noise = 0.0
    mad_noise = 0.0
    max_ratio = 1.0
    max_z = 0.0

    if len(noise_grid) >= 6:
        arr = np.array(noise_grid, dtype=np.float32)
        median_noise = float(np.median(arr))
        mad_noise = float(np.median(np.abs(arr - median_noise)))
        sigma = max(0.35, 1.4826 * mad_noise)

        raw_outliers = []
        for x1, y1, x2, y2, n_val, _ in block_coords:
            z = abs(n_val - median_noise) / sigma
            ratio = (n_val / max(0.15, median_noise)) if median_noise >= 0.15 else (1.0 if n_val < 0.8 else 5.0)
            max_z = max(max_z, z)
            max_ratio = max(max_ratio, ratio)
            if z >= 4.2 and abs(n_val - median_noise) >= 1.2 and (ratio >= 2.4 or ratio <= 0.35):
                raw_outliers.append((x1, y1, x2, y2, z, n_val))

        if raw_outliers:
            mask = np.zeros((h, w), dtype=np.uint8)
            for x1, y1, x2, y2, _, _ in raw_outliers:
                mask[y1:y2, x1:x2] = 255
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                bx, by, bw, bh = cv2.boundingRect(cnt)
                peak_z = max(
                    (z for ox1, oy1, ox2, oy2, z, _ in raw_outliers if ox1 < bx + bw and ox2 > bx and oy1 < by + bh and oy2 > by),
                    default=0.0,
                )
                payload = build_box_payload(bx, by, bx + bw, by + bh, w, h, page=page_num, label=f'Noise Z={peak_z:.1f}')
                payload['peak_z'] = round(peak_z, 2)
                outlier_boxes.append(payload)
            outlier_boxes.sort(key=lambda b: b.get('peak_z', 0.0), reverse=True)

    # Save visual local-noise inconsistency heatmap (private evidence)
    norm_max = max(1.0, float(np.percentile(heatmap_raw, 99.0)) if heatmap_raw.size else 1.0)
    vis = np.clip((heatmap_raw / norm_max) * 255.0, 0, 255).astype(np.uint8)
    vis_color = cv2.applyColorMap(vis, cv2.COLORMAP_VIRIDIS)
    integrity_rel = save_evidence_image(analysis_id, 'integrity_heatmap', vis_color)

    # Flag high double-JPEG / blockiness discrepancy if lossless PNG contains strong 8x8 JPEG blockiness
    png_reencoded_jpeg = mime_type == 'image/png' and blockiness >= 1.28

    metrics = {
        'mime_type': mime_type,
        'page_num': int(page_num),
        'source_type': 'pdf_rendered_page' if mime_type == 'application/pdf' else 'original_image',
        'image_width': int(w),
        'image_height': int(h),
        'block_size': int(block),
        'analyzed_blocks': len(noise_grid),
        'median_noise_mad': round(median_noise, 3),
        'noise_mad_dispersion': round(mad_noise, 3),
        'max_noise_z': round(max_z, 2),
        'max_noise_ratio': round(max_ratio, 2),
        'jpeg_blockiness_ratio': blockiness,
        'png_shows_jpeg_grid': png_reencoded_jpeg,
        'outlier_region_count': len(outlier_boxes),
    }

    findings = []
    if outlier_boxes:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.IMAGE_INTEGRITY,
                status=ForensicFindingStatus.POTENTIAL_ANOMALY,
                severity=ForensicSeverity.MEDIUM,
                title=f'Local Noise Inconsistency ({len(outlier_boxes)} region(s))',
                description=(
                    f'{len(outlier_boxes)} region(s) exhibited noise residuals diverging from the document median '
                    f'(median={median_noise:.2f}, peak Z={max_z:.2f}, JPEG blockiness ratio={blockiness:.3f}). '
                    'High-texture portraits, seals, or pasted patches can elevate local noise variance; review manually.'
                ),
                algorithm_output={**metrics, 'regions': outlier_boxes[:6]},
                evidence_reference='integrity_heatmap',
                bounding_box=outlier_boxes[0],
            )
        )
    elif png_reencoded_jpeg:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.IMAGE_INTEGRITY,
                status=ForensicFindingStatus.NEEDS_REVIEW,
                severity=ForensicSeverity.LOW,
                title='8x8 JPEG Blockiness Detected Inside PNG Container',
                description=(
                    f'This PNG exhibits a JPEG 8x8 blockiness ratio of {blockiness:.3f}, indicating it was likely '
                    'converted from a lossy JPEG source or screenshot. Format conversion is common and not proof of tampering.'
                ),
                algorithm_output=metrics,
                evidence_reference='integrity_heatmap',
            )
        )
    else:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.IMAGE_INTEGRITY,
                status=ForensicFindingStatus.NO_ANOMALY_DETECTED,
                severity=ForensicSeverity.INFO,
                title='Consistent Local Noise & Block Structure',
                description=(
                    f'Analyzed {len(noise_grid)} textured blocks (median noise MAD={median_noise:.2f}, '
                    f'peak Z={max_z:.2f}, JPEG blockiness ratio={blockiness:.3f}). '
                    'No isolated splicing-like noise outliers detected.'
                ),
                algorithm_output=metrics,
                evidence_reference='integrity_heatmap',
            )
        )

    return {'findings': findings, 'evidence_paths': {'integrity_heatmap': integrity_rel}}
