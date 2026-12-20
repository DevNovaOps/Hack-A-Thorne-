"""Preliminary image-based ink stamp and signature anomaly analysis."""

import cv2
import numpy as np

from apps.forensics.models import ForensicDetectionType, ForensicFindingStatus, ForensicSeverity

from .evidence import build_box_payload, make_finding, save_evidence_image
from .image_integrity import _estimate_noise_mad


def analyze_stamps_and_signatures(
    bgr_image: np.ndarray,
    ela_gray: np.ndarray | None,
    analysis_id,
    page_num: int = 1,
) -> dict:
    """Detect strong chromatic stamp candidates and inspect local compression/boundary cues.

    Does NOT verify cryptographic or official issuing-authority seal authenticity.
    """
    h, w = bgr_image.shape[:2]
    hsv = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)

    # Separate chromatic ink masks (red vs blue/violet) so a blue document border never swallows an inner red stamp
    red1 = cv2.inRange(hsv, (0, 75, 45), (14, 255, 255))
    red2 = cv2.inRange(hsv, (162, 75, 45), (180, 255, 255))
    red_mask = cv2.bitwise_or(red1, red2)
    blue_purple_mask = cv2.inRange(hsv, (100, 65, 40), (155, 255, 255))

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    min_area = float(h * w) * 0.004
    max_area = float(h * w) * 0.35
    candidates = []

    for ink_label, mask in (('red_ink', red_mask), ('blue_ink', blue_purple_mask)):
        closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area or area > max_area:
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            aspect = bw / max(1.0, float(bh))
            if aspect < 0.35 or aspect > 2.8:
                continue
            # Avoid duplicate nested contours from the same stamp
            if any(
                abs(x - c['x1']) < 18 and abs(y - c['y1']) < 18 and abs((x + bw) - c['x2']) < 18 and abs((y + bh) - c['y2']) < 18
                for c in candidates
            ):
                continue
            ink_density = float(cv2.countNonZero(mask[y:y + bh, x:x + bw])) / float(max(1, bw * bh))
            # Stamps have moderate ink coverage (outline + lettering), not solid banner headers
            if ink_density < 0.04 or ink_density > 0.72:
                continue
            local_noise = _estimate_noise_mad(gray[y:y + bh, x:x + bw])
            ela_val = float(ela_gray[y:y + bh, x:x + bw].mean()) if ela_gray is not None else None
            # Distinguish stamp-like seals vs thin ink signatures vs solid colored artwork (heuristic only)
            perimeter = cv2.arcLength(cnt, True)
            circularity = (4.0 * np.pi * area) / max(1.0, perimeter * perimeter)
            if circularity >= 0.42 and 0.05 <= ink_density <= 0.55 and 0.55 <= aspect <= 1.85:
                region_kind = 'stamp_candidate'
            elif (aspect >= 2.0 or aspect <= 0.5) and ink_density <= 0.25:
                region_kind = 'handwritten_ink_or_signature'
            elif ink_density >= 0.50:
                region_kind = 'colored_artwork_or_banner'
            else:
                region_kind = 'other_colored_region'
            bp = build_box_payload(x, y, x + bw, y + bh, w, h, page=page_num, label=f'{region_kind.replace("_", " ").title()} {len(candidates) + 1}')
            candidates.append(
                {
                    **bp,
                    'region_classification': region_kind,
                    'circularity': round(float(circularity), 3),
                    'ink_channel': ink_label,
                    'ink_density': round(ink_density, 3),
                    'area_ratio': round(area / float(max(1, h * w)), 4),
                    'local_noise_mad': round(local_noise, 3),
                    'ela_mean': round(ela_val, 3) if ela_val is not None else None,
                }
            )

    candidates.sort(key=lambda c: c['area_ratio'], reverse=True)
    candidates = candidates[:6]

    if not candidates:
        return {
            'findings': [
                make_finding(
                    detection_type=ForensicDetectionType.STAMP_SIGNATURE,
                    status=ForensicFindingStatus.NO_ANOMALY_DETECTED,
                    severity=ForensicSeverity.INFO,
                    title='No Prominent Chromatic Stamp Regions Detected',
                    description=(
                        'Preliminary HSV ink segmentation found no large red/blue/violet stamp candidates. '
                        'Note: monochrome black stamps and faint seals are not captured by this check, and '
                        'official stamp authenticity cannot be cryptographically verified from pixels alone.'
                    ),
                    algorithm_output={'stamp_candidates': 0, 'official_verification': False},
                )
            ],
            'evidence_paths': {},
        }

    overlay = bgr_image.copy()
    for c in candidates:
        cv2.rectangle(overlay, (c['x1'], c['y1']), (c['x2'], c['y2']), (255, 0, 220), 3)
    stamp_rel = save_evidence_image(analysis_id, 'stamp_overlay', overlay)

    return {
        'findings': [
            make_finding(
                detection_type=ForensicDetectionType.STAMP_SIGNATURE,
                status=ForensicFindingStatus.NEEDS_REVIEW,
                severity=ForensicSeverity.INFO,
                title=f'{len(candidates)} Stamp/Colored Ink Region(s) Flagged for Review',
                description=(
                    f'Detected {len(candidates)} prominent colored ink/stamp region(s) using HSV segmentation. '
                    'This preliminary check highlights stamp boundaries and local metrics for officer review; '
                    'it does not verify official seal authenticity or detect forged signatures conclusively.'
                ),
                algorithm_output={
                    'stamp_candidates': len(candidates),
                    'official_verification': False,
                    'regions': candidates,
                },
                evidence_reference='stamp_overlay',
                bounding_box=candidates[0],
            )
        ],
        'evidence_paths': {'stamp_overlay': stamp_rel},
    }
