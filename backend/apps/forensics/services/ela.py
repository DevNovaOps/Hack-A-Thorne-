"""Error Level Analysis (ELA) service for JPEG documents."""

import io

import cv2
import numpy as np
from django.conf import settings
from PIL import Image

from apps.forensics.models import ForensicDetectionType, ForensicFindingStatus, ForensicSeverity

from .evidence import build_box_payload, make_finding, save_evidence_image


def analyze_ela(
    raw_bytes: bytes,
    mime_type: str,
    analysis_id,
    page_num: int = 1,
    quality: int | None = None,
) -> dict:
    """Perform controlled JPEG recompression ELA without modifying the original file.

    Returns dict with keys: findings (list[dict]), evidence_paths (dict), ela_gray (np.ndarray | None).
    """
    q = int(quality if quality is not None else getattr(settings, 'FORENSICS_ELA_QUALITY', 90))
    if mime_type != 'image/jpeg':
        reason = (
            'Error Level Analysis relies on lossy JPEG DCT quantization grids and is not reliable '
            f'for {mime_type} files. Original lossless/container structure was preserved without '
            'fabricating an ELA score.'
        )
        return {
            'findings': [
                make_finding(
                    detection_type=ForensicDetectionType.ELA,
                    status=ForensicFindingStatus.NOT_APPLICABLE,
                    severity=ForensicSeverity.INFO,
                    title=f'ELA Not Applicable for {mime_type.split("/")[-1].upper()}',
                    description=reason,
                    algorithm_output={'mime_type': mime_type, 'recompression_quality': None, 'applicable': False},
                    evidence_reference='',
                )
            ],
            'evidence_paths': {},
            'ela_gray': None,
        }

    with Image.open(io.BytesIO(raw_bytes)) as img:
        orig_rgb = img.convert('RGB')
        orig_arr = np.asarray(orig_rgb, dtype=np.float32)

        buf = io.BytesIO()
        orig_rgb.save(buf, format='JPEG', quality=q)
        buf.seek(0)
        with Image.open(buf) as recomp:
            recomp_arr = np.asarray(recomp.convert('RGB'), dtype=np.float32)

    diff = np.abs(orig_arr - recomp_arr)
    gray_diff = diff.mean(axis=2)  # raw pixel error magnitude [0..255]
    h, w = gray_diff.shape

    max_diff = float(gray_diff.max()) if gray_diff.size else 0.0
    mean_diff = float(gray_diff.mean()) if gray_diff.size else 0.0
    std_diff = float(gray_diff.std()) if gray_diff.size else 0.0

    # Generate visually legible amplified heatmap (preserve raw gray_diff for downstream modules)
    scale = 255.0 / max(12.0, float(np.percentile(gray_diff, 99.5)) if gray_diff.size else 12.0)
    vis_u8 = np.clip(gray_diff * scale, 0, 255).astype(np.uint8)
    heatmap_bgr = cv2.applyColorMap(vis_u8, cv2.COLORMAP_INFERNO)
    ela_rel = save_evidence_image(analysis_id, 'ela_heatmap', heatmap_bgr)

    # Grid-based robust outlier analysis using median & MAD to avoid global-compression false positives
    block = max(32, min(64, min(h, w) // 10))
    blocks = []
    for y in range(0, h - block + 1, block):
        for x in range(0, w - block + 1, block):
            patch = gray_diff[y:y + block, x:x + block]
            # Ignore completely flat/blank white background blocks with near-zero edge variance
            orig_patch = orig_arr[y:y + block, x:x + block]
            if float(orig_patch.std()) < 4.0:
                continue
            blocks.append((x, y, x + block, y + block, float(patch.mean()), float(patch.std())))

    findings = []
    outlier_boxes = []
    median_err = 0.0
    mad_err = 0.0
    max_z = 0.0

    if len(blocks) >= 6:
        means = np.array([b[4] for b in blocks], dtype=np.float32)
        median_err = float(np.median(means))
        mad_err = float(np.median(np.abs(means - median_err)))
        robust_sigma = max(1.0, 1.4826 * mad_err)

        raw_outliers = []
        for x1, y1, x2, y2, bmean, bstd in blocks:
            z = (bmean - median_err) / robust_sigma
            if z > max_z:
                max_z = z
            # Require meaningful absolute difference (> 3.0 grey levels above median) AND statistical outlier
            if z >= 4.0 and (bmean - median_err) >= 3.0 and bmean >= 5.5:
                raw_outliers.append((x1, y1, x2, y2, bmean, z))

        # Merge adjacent outlier cells into compact bounding boxes
        outlier_boxes = _merge_boxes(raw_outliers, w, h, page_num)

    metrics = {
        'applicable': True,
        'recompression_quality': q,
        'image_width': int(w),
        'image_height': int(h),
        'mean_error': round(mean_diff, 3),
        'std_error': round(std_diff, 3),
        'max_error': round(max_diff, 3),
        'block_size': int(block),
        'analyzed_blocks': len(blocks),
        'median_block_error': round(median_err, 3),
        'mad_block_error': round(mad_err, 3),
        'max_robust_z': round(max_z, 2),
        'outlier_region_count': len(outlier_boxes),
        'heatmap_scale_factor': round(scale, 2),
    }

    if len(blocks) < 6 or (mean_diff < 0.35 and max_diff < 2.0):
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.ELA,
                status=ForensicFindingStatus.NEEDS_REVIEW,
                severity=ForensicSeverity.LOW,
                title='Low ELA Signal (Heavily Compressed or Uniform JPEG)',
                description=(
                    'Recompression difference is very low across the image, which commonly happens after '
                    'multiple JPEG saves (e.g. messaging apps or social platforms). ELA cannot reliably '
                    'distinguish edits from uniform re-encoding.'
                ),
                algorithm_output=metrics,
                evidence_reference='ela_heatmap',
            )
        )
    elif outlier_boxes:
        primary = outlier_boxes[0]
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.ELA,
                status=ForensicFindingStatus.POTENTIAL_ANOMALY,
                severity=ForensicSeverity.MEDIUM,
                title=f'Localized Compression Inconsistency ({len(outlier_boxes)} region(s))',
                description=(
                    f'{len(outlier_boxes)} localized JPEG region(s) showed elevated recompression error '
                    f'(peak robust Z-score: {max_z:.2f}, median block error: {median_err:.2f}). '
                    'Elevated ELA can reflect spliced or re-saved areas, high-contrast edges, or stamps; '
                    'this indicator is not proof of forgery and requires manual review.'
                ),
                algorithm_output={**metrics, 'regions': outlier_boxes[:6]},
                evidence_reference='ela_heatmap',
                bounding_box=primary,
            )
        )
    else:
        findings.append(
            make_finding(
                detection_type=ForensicDetectionType.ELA,
                status=ForensicFindingStatus.NO_ANOMALY_DETECTED,
                severity=ForensicSeverity.INFO,
                title='Consistent JPEG Error Level Distribution',
                description=(
                    f'No statistically isolated compression outliers were detected at JPEG quality {q} '
                    f'(analyzed {len(blocks)} textured blocks, median error {median_err:.2f}, peak Z={max_z:.2f}).'
                ),
                algorithm_output=metrics,
                evidence_reference='ela_heatmap',
            )
        )

    return {
        'findings': findings,
        'evidence_paths': {'ela_heatmap': ela_rel},
        'ela_gray': gray_diff,
    }


def _merge_boxes(raw_outliers: list[tuple], img_w: int, img_h: int, page_num: int) -> list[dict]:
    if not raw_outliers:
        return []
    mask = np.zeros((img_h, img_w), dtype=np.uint8)
    for x1, y1, x2, y2, _, _ in raw_outliers:
        mask[y1:y2, x1:x2] = 255
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        # Rank by peak Z overlapping contour box
        peak_z = max(
            (z for ox1, oy1, ox2, oy2, _, z in raw_outliers if ox1 < x + bw and ox2 > x and oy1 < y + bh and oy2 > y),
            default=0.0,
        )
        payload = build_box_payload(x, y, x + bw, y + bh, img_w, img_h, page=page_num, label=f'ELA Z={peak_z:.1f}')
        payload['peak_z'] = round(peak_z, 2)
        boxes.append(payload)
    boxes.sort(key=lambda b: b.get('peak_z', 0.0), reverse=True)
    return boxes
