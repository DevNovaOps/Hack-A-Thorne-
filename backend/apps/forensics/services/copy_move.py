"""Copy-move forgery detection using ORB keypoints and displacement-vector clustering."""

from collections import defaultdict

import cv2
import numpy as np

from apps.forensics.models import ForensicDetectionType, ForensicFindingStatus, ForensicSeverity

from .evidence import build_box_payload, make_finding, save_evidence_image


def analyze_copy_move(bgr_image: np.ndarray, analysis_id, page_num: int = 1) -> dict:
    """Detect duplicated non-trivial regions while resisting repetitive-pattern false positives.

    Returns dict with keys: findings (list[dict]), evidence_paths (dict).
    """
    h, w = bgr_image.shape[:2]
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)

    # Downscale oversized frames so ORB stays fast and memory-bounded
    scale = 1.0
    if max(h, w) > 1600:
        scale = 1600.0 / float(max(h, w))
        work = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    else:
        work = gray

    wh, ww = work.shape[:2]
    orb = cv2.ORB_create(nfeatures=2500, scaleFactor=1.2, nlevels=8, fastThreshold=15)
    keypoints, descriptors = orb.detectAndCompute(work, None)

    if descriptors is None or len(keypoints) < 20:
        return {
            'findings': [
                make_finding(
                    detection_type=ForensicDetectionType.COPY_MOVE,
                    status=ForensicFindingStatus.NEEDS_REVIEW,
                    severity=ForensicSeverity.INFO,
                    title='Insufficient Texture for Copy-Move Analysis',
                    description=(
                        f'Only {0 if descriptors is None else len(keypoints)} ORB keypoint(s) were detected; '
                        'copy-move matching requires richer local texture.'
                    ),
                    algorithm_output={'keypoint_count': 0 if descriptors is None else len(keypoints)},
                )
            ],
            'evidence_paths': {},
        }

    # Self-match using BFMatcher (k=4 so we can exclude self-match + tight spatial neighbors)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    knn_matches = matcher.knnMatch(descriptors, descriptors, k=4)

    min_spatial_dist = max(48.0, min(ww, wh) * 0.08)
    candidate_pairs = []

    for matches in knn_matches:
        if len(matches) < 2:
            continue
        q_idx = matches[0].queryIdx
        p1 = keypoints[q_idx].pt
        # Collect distant non-self matches
        distant = []
        for m in matches:
            if m.trainIdx == q_idx:
                continue
            p2 = keypoints[m.trainIdx].pt
            dist = float(np.hypot(p1[0] - p2[0], p1[1] - p2[1]))
            if dist >= min_spatial_dist:
                distant.append((m, p2, dist))
        if not distant:
            continue
        best_m, best_p2, best_dist = distant[0]
        # Lowe-style ratio check when a second distant match exists, plus tight Hamming ceiling
        if best_m.distance > 28:
            continue
        if len(distant) >= 2 and best_m.distance >= 0.72 * distant[1][0].distance:
            continue
        # Canonical direction so (dx, dy) and (-dx, -dy) vote in the same translation cluster
        if (p1[0], p1[1]) <= (best_p2[0], best_p2[1]):
            a, b = p1, best_p2
        else:
            a, b = best_p2, p1
        dx, dy = b[0] - a[0], b[1] - a[1]
        candidate_pairs.append((a, b, dx, dy, int(best_m.distance)))

    # Cluster translation vectors (dx, dy) into quantized bins (16px tolerance)
    bin_size = 16.0
    bins: dict[tuple[int, int], list[tuple]] = defaultdict(list)
    for pair in candidate_pairs:
        bx = int(round(pair[2] / bin_size))
        by = int(round(pair[3] / bin_size))
        bins[(bx, by)].append(pair)

    # Merge 3x3 neighboring bins to tolerate slight rounding differences
    best_cluster: list[tuple] = []
    seen_keys = set()
    for (bx, by) in list(bins.keys()):
        if (bx, by) in seen_keys:
            continue
        cluster = []
        for nx in (bx - 1, bx, bx + 1):
            for ny in (by - 1, by, by + 1):
                cluster.extend(bins.get((nx, ny), []))
        # Deduplicate pairs inside cluster by rounded source coordinates
        uniq = {}
        for item in cluster:
            k = (int(item[0][0] // 4), int(item[0][1] // 4), int(item[1][0] // 4), int(item[1][1] // 4))
            uniq[k] = item
        vals = list(uniq.values())
        if len(vals) > len(best_cluster):
            best_cluster = vals
        seen_keys.add((bx, by))

    # Suppress repetitive grid/background templates: require spatial spread >= 28px in both source clusters
    # AND distinct matched count >= 10 AND not spread uniformly across the entire document (template grid)
    is_valid_clone = False
    src_box = None
    dst_box = None
    spread_info = {}
    if len(best_cluster) >= 10:
        src_pts = np.array([c[0] for c in best_cluster], dtype=np.float32)
        dst_pts = np.array([c[1] for c in best_cluster], dtype=np.float32)
        src_span_x = float(src_pts[:, 0].max() - src_pts[:, 0].min())
        src_span_y = float(src_pts[:, 1].max() - src_pts[:, 1].min())
        dst_span_x = float(dst_pts[:, 0].max() - dst_pts[:, 0].min())
        dst_span_y = float(dst_pts[:, 1].max() - dst_pts[:, 1].min())

        src_area_ratio = (src_span_x * src_span_y) / float(max(1, ww * wh))
        # Periodic backgrounds (checkerboard/guilloche) span nearly the whole page (> 42% area)
        is_compact_clone = (
            max(src_span_x, src_span_y) >= 24.0
            and max(dst_span_x, dst_span_y) >= 24.0
            and src_area_ratio < 0.35
        )
        # Verify geometric consistency: distance std relative to translation magnitude must be small
        dxs = np.array([c[2] for c in best_cluster], dtype=np.float32)
        dys = np.array([c[3] for c in best_cluster], dtype=np.float32)
        trans_std = float(np.hypot(dxs.std(), dys.std()))
        # Check non-uniformity of descriptor match count: repetitive grids yield many competing bins
        strong_bins = sum(1 for v in bins.values() if len(v) >= 6)

        spread_info = {
            'src_area_ratio': round(src_area_ratio, 4),
            'translation_std_px': round(trans_std, 2),
            'competing_strong_bins': strong_bins,
        }
        if is_compact_clone and trans_std <= 20.0 and strong_bins <= 6:
            is_valid_clone = True
            inv = 1.0 / scale
            pad = 10.0 * inv
            src_box = build_box_payload(
                src_pts[:, 0].min() * inv - pad,
                src_pts[:, 1].min() * inv - pad,
                src_pts[:, 0].max() * inv + pad,
                src_pts[:, 1].max() * inv + pad,
                w,
                h,
                page=page_num,
                label='Cloned region A',
            )
            dst_box = build_box_payload(
                dst_pts[:, 0].min() * inv - pad,
                dst_pts[:, 1].min() * inv - pad,
                dst_pts[:, 0].max() * inv + pad,
                dst_pts[:, 1].max() * inv + pad,
                w,
                h,
                page=page_num,
                label='Cloned region B',
            )

    metrics = {
        'algorithm': 'ORB+BFMatcher-Hamming+TranslationClustering',
        'keypoint_count': int(len(keypoints)),
        'raw_candidate_pairs': int(len(candidate_pairs)),
        'largest_cluster_matches': int(len(best_cluster)),
        'total_translation_bins': int(len(bins)),
        **spread_info,
    }

    evidence_paths = {}
    if is_valid_clone and src_box and dst_box:
        overlay = bgr_image.copy()
        inv = 1.0 / scale
        for a, b, _, _, _ in best_cluster[:80]:
            pa = (int(round(a[0] * inv)), int(round(a[1] * inv)))
            pb = (int(round(b[0] * inv)), int(round(b[1] * inv)))
            cv2.line(overlay, pa, pb, (0, 140, 255), 2)
            cv2.circle(overlay, pa, 4, (0, 255, 255), -1)
            cv2.circle(overlay, pb, 4, (0, 80, 255), -1)
        cv2.rectangle(overlay, (src_box['x1'], src_box['y1']), (src_box['x2'], src_box['y2']), (0, 255, 255), 3)
        cv2.rectangle(overlay, (dst_box['x1'], dst_box['y1']), (dst_box['x2'], dst_box['y2']), (0, 80, 255), 3)
        cm_rel = save_evidence_image(analysis_id, 'copy_move_overlay', overlay)
        evidence_paths['copy_move_overlay'] = cm_rel

        finding = make_finding(
            detection_type=ForensicDetectionType.COPY_MOVE,
            status=ForensicFindingStatus.POTENTIAL_ANOMALY,
            severity=ForensicSeverity.HIGH,
            title=f'Potential Duplicated Region ({len(best_cluster)} matched keypoints)',
            description=(
                f'ORB feature matching found a geometrically consistent cluster of {len(best_cluster)} '
                'descriptor pairs sharing the same translation vector between two separate regions. '
                'Identical logos, security stamps, or repeated template icons can occasionally match; '
                'verify visually using the copy-move overlay.'
            ),
            algorithm_output={**metrics, 'region_a': src_box, 'region_b': dst_box},
            evidence_reference='copy_move_overlay',
            bounding_box=dst_box,
        )
    else:
        note = ''
        if spread_info.get('competing_strong_bins', 0) > 6 or spread_info.get('src_area_ratio', 0.0) >= 0.35:
            note = ' Repetitive background/template patterns were detected and suppressed to avoid false positives.'
        finding = make_finding(
            detection_type=ForensicDetectionType.COPY_MOVE,
            status=ForensicFindingStatus.NO_ANOMALY_DETECTED,
            severity=ForensicSeverity.INFO,
            title='No Compact Copy-Move Cluster Detected',
            description=(
                f'Evaluated {len(keypoints)} ORB keypoints ({len(candidate_pairs)} candidate pairs, '
                f'largest coherent cluster: {len(best_cluster)}).' + note
            ),
            algorithm_output=metrics,
            evidence_reference='',
        )

    return {'findings': [finding], 'evidence_paths': evidence_paths}
