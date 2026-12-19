"""OCR-coupled forensic text region consistency analysis."""

import cv2
import numpy as np

from apps.forensics.models import ForensicDetectionType, ForensicFindingStatus, ForensicSeverity

from .evidence import build_box_payload, make_finding, save_evidence_image
from .image_integrity import _estimate_noise_mad


def _extract_ocr_boxes(ocr_result, page_num: int, img_w: int, img_h: int) -> list[dict]:
    """Map OCRResult pages_data boxes cleanly onto the original image coordinate frame."""
    if ocr_result is None:
        return []
    pages_data = ocr_result.pages_data or []
    page_entry = next((p for p in pages_data if int(p.get('page') or 1) == page_num), None)
    if not page_entry:
        return []

    src_w = float(page_entry.get('width') or img_w)
    src_h = float(page_entry.get('height') or img_h)
    sx = img_w / max(1.0, src_w)
    sy = img_h / max(1.0, src_h)

    boxes = []
    for ln in page_entry.get('lines') or []:
        raw_box = ln.get('box')
        txt = (ln.get('text') or '').strip()
        if not raw_box or len(raw_box) < 4 or not txt:
            continue
        xs = [float(pt[0]) * sx for pt in raw_box]
        ys = [float(pt[1]) * sy for pt in raw_box]
        x1, y1 = max(0, int(round(min(xs)))), max(0, int(round(min(ys))))
        x2, y2 = min(img_w, int(round(max(xs)))), min(img_h, int(round(max(ys))))
        if (x2 - x1) < 12 or (y2 - y1) < 8:
            continue
        # Do not store sensitive OCR text in forensic findings; keep only anonymized label index & metrics
        boxes.append({'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'confidence': ln.get('confidence')})
    return boxes


def analyze_text_regions(
    bgr_image: np.ndarray,
    ocr_result,
    ela_gray: np.ndarray | None,
    analysis_id,
    page_num: int = 1,
) -> dict:
    """Compare local sharpness, noise, and ELA error across OCR text bounding boxes."""
    if ocr_result is None:
        return {
            'findings': [
                make_finding(
                    detection_type=ForensicDetectionType.TEXT_REGION,
                    status=ForensicFindingStatus.NEEDS_REVIEW,
                    severity=ForensicSeverity.INFO,
                    title='OCR Results Required for Text-Region Forensics',
                    description=(
                        'No persisted OCR result was found for this document. Run Step 3 (OCR Extraction) '
                        'and re-run forensic analysis to inspect individual text regions.'
                    ),
                    algorithm_output={'ocr_available': False, 'analyzed_regions': 0},
                )
            ],
            'evidence_paths': {},
        }

    h, w = bgr_image.shape[:2]
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    boxes = _extract_ocr_boxes(ocr_result, page_num, w, h)

    if len(boxes) < 3:
        return {
            'findings': [
                make_finding(
                    detection_type=ForensicDetectionType.TEXT_REGION,
                    status=ForensicFindingStatus.NEEDS_REVIEW,
                    severity=ForensicSeverity.INFO,
                    title='Insufficient Text Boxes for Comparative Analysis',
                    description=(
                        f'Found {len(boxes)} OCR text region(s) on page {page_num}. '
                        'At least 3 regions are required to compare local sharpness, noise, and compression baselines.'
                    ),
                    algorithm_output={'ocr_available': True, 'analyzed_regions': len(boxes)},
                )
            ],
            'evidence_paths': {},
        }

    region_stats = []
    for idx, box in enumerate(boxes):
        x1, y1, x2, y2 = box['x1'], box['y1'], box['x2'], box['y2']
        patch = gray[y1:y2, x1:x2]
        sharpness = float(cv2.Laplacian(patch, cv2.CV_32F).var())
        noise = _estimate_noise_mad(patch)
        ela_mean = float(ela_gray[y1:y2, x1:x2].mean()) if ela_gray is not None else None
        region_stats.append(
            {
                'index': idx + 1,
                'x1': x1,
                'y1': y1,
                'x2': x2,
                'y2': y2,
                'sharpness': sharpness,
                'noise': noise,
                'ela_mean': ela_mean,
            }
        )

    sharp_arr = np.array([r['sharpness'] for r in region_stats], dtype=np.float32)
    noise_arr = np.array([r['noise'] for r in region_stats], dtype=np.float32)
    sharp_med = float(np.median(sharp_arr))
    sharp_mad = max(10.0, 1.4826 * float(np.median(np.abs(sharp_arr - sharp_med))))
    noise_med = float(np.median(noise_arr))
    noise_mad = max(0.5, 1.4826 * float(np.median(np.abs(noise_arr - noise_med))))

    ela_med = None
    ela_mad = None
    if ela_gray is not None:
        ela_arr = np.array([r['ela_mean'] for r in region_stats if r['ela_mean'] is not None], dtype=np.float32)
        if ela_arr.size >= 3:
            ela_med = float(np.median(ela_arr))
            ela_mad = max(1.0, 1.4826 * float(np.median(np.abs(ela_arr - ela_med))))

    anomalies = []
    for r in region_stats:
        sz = abs(r['sharpness'] - sharp_med) / sharp_mad
        nz = abs(r['noise'] - noise_med) / noise_mad
        ez = abs(r['ela_mean'] - ela_med) / ela_mad if (ela_med is not None and r['ela_mean'] is not None) else 0.0
        flags = []
        if ez >= 3.8 and (r['ela_mean'] - ela_med) >= 2.5:
            flags.append('elevated_ela')
        if nz >= 4.0 and abs(r['noise'] - noise_med) >= 1.5:
            flags.append('noise_outlier')
        if sz >= 4.5 and r['sharpness'] > sharp_med * 2.5:
            flags.append('sharpness_outlier')
        if flags:
            bp = build_box_payload(r['x1'], r['y1'], r['x2'], r['y2'], w, h, page=page_num, label=f'Text #{r["index"]}')
            anomalies.append(
                {
                    **bp,
                    'region_index': r['index'],
                    'flags': flags,
                    'ela_z': round(ez, 2),
                    'noise_z': round(nz, 2),
                    'sharpness_z': round(sz, 2),
                }
            )

    overlay = bgr_image.copy()
    flagged_indices = {a['region_index'] for a in anomalies}
    for r in region_stats:
        color = (0, 69, 255) if r['index'] in flagged_indices else (40, 200, 110)
        thickness = 3 if r['index'] in flagged_indices else 1
        cv2.rectangle(overlay, (r['x1'], r['y1']), (r['x2'], r['y2']), color, thickness)
    text_rel = save_evidence_image(analysis_id, 'text_overlay', overlay)

    metrics = {
        'ocr_available': True,
        'analyzed_regions': len(region_stats),
        'flagged_regions': len(anomalies),
        'median_sharpness': round(sharp_med, 2),
        'median_noise_mad': round(noise_med, 3),
        'median_ela_error': round(ela_med, 3) if ela_med is not None else None,
        'anomalies': anomalies[:8],
    }

    if anomalies:
        finding = make_finding(
            detection_type=ForensicDetectionType.TEXT_REGION,
            status=ForensicFindingStatus.POTENTIAL_ANOMALY,
            severity=ForensicSeverity.MEDIUM,
            title=f'Text-Region Quality/Compression Outliers ({len(anomalies)} box(es))',
            description=(
                f'{len(anomalies)} of {len(region_stats)} OCR text region(s) diverged from the page median '
                'in compression error, local noise, or sharpness. Different print layers, stamps crossing text, '
                'or fonts can trigger variance and do not automatically indicate fraud; inspect highlighted boxes.'
            ),
            algorithm_output=metrics,
            evidence_reference='text_overlay',
            bounding_box=anomalies[0],
        )
    else:
        finding = make_finding(
            detection_type=ForensicDetectionType.TEXT_REGION,
            status=ForensicFindingStatus.NO_ANOMALY_DETECTED,
            severity=ForensicSeverity.INFO,
            title='Consistent Text-Region Imaging Characteristics',
            description=(
                f'Compared {len(region_stats)} OCR text bounding boxes (median sharpness={sharp_med:.1f}, '
                f'median noise MAD={noise_med:.2f}). No statistically isolated text-box anomalies detected.'
            ),
            algorithm_output=metrics,
            evidence_reference='text_overlay',
        )

    return {'findings': [finding], 'evidence_paths': {'text_overlay': text_rel}}
