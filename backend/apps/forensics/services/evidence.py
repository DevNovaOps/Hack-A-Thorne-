"""Private forensic evidence storage helper with path-traversal protection."""

import re
from pathlib import Path

import cv2
import numpy as np
from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_EVIDENCE_KEYS = {
    'ela_heatmap',
    'copy_move_overlay',
    'integrity_heatmap',
    'portrait_overlay',
    'stamp_overlay',
    'text_overlay',
}
_SAFE_KEY_RE = re.compile(r'^[a-z0-9_]+$')


def _evidence_root() -> Path:
    root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_resolve(relative_path: str) -> Path:
    normalized = str(relative_path or '').lstrip('/\\')
    root = _evidence_root()
    candidate = (root / normalized).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValidationError('Invalid forensic evidence path.') from exc
    return candidate


def save_evidence_image(analysis_id, evidence_key: str, bgr_image: np.ndarray) -> str:
    """Persist a generated forensic PNG under PRIVATE_MEDIA_ROOT/forensics/<analysis_id>/."""
    if evidence_key not in ALLOWED_EVIDENCE_KEYS or not _SAFE_KEY_RE.match(evidence_key):
        raise ValueError(f'Unsupported evidence key: {evidence_key}')
    rel_dir = Path('forensics') / str(analysis_id)
    out_dir = _safe_resolve(str(rel_dir))
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f'{evidence_key}.png'
    out_path = _safe_resolve(str(rel_dir / filename))
    ok = cv2.imwrite(str(out_path), bgr_image)
    if not ok:
        raise RuntimeError(f'Failed to write forensic evidence image: {filename}')
    return str(rel_dir / filename).replace('\\', '/')


def open_evidence_file(relative_path: str):
    """Safely open a private forensic evidence PNG for authenticated streaming."""
    full_path = _safe_resolve(relative_path)
    if not full_path.is_file():
        raise FileNotFoundError('Forensic evidence image not found.')
    return open(full_path, 'rb')


def build_box_payload(x1: float, y1: float, x2: float, y2: float, img_w: int, img_h: int, page: int = 1, label: str = '') -> dict:
    """Build normalized and pixel bounding box metadata for UI SVG overlays."""
    ix1, iy1 = max(0, int(round(x1))), max(0, int(round(y1)))
    ix2, iy2 = min(img_w, int(round(x2))), min(img_h, int(round(y2)))
    return {
        'page': page,
        'label': label,
        'image_width': int(img_w),
        'image_height': int(img_h),
        'x1': ix1,
        'y1': iy1,
        'x2': ix2,
        'y2': iy2,
        'nx1': round(ix1 / max(1, img_w), 4),
        'ny1': round(iy1 / max(1, img_h), 4),
        'nx2': round(ix2 / max(1, img_w), 4),
        'ny2': round(iy2 / max(1, img_h), 4),
    }


def make_finding(
    detection_type: str,
    status: str,
    severity: str,
    title: str,
    description: str,
    algorithm_output: dict | None = None,
    evidence_reference: str = '',
    bounding_box: dict | None = None,
    confidence: float | None = None,
) -> dict:
    """Build a standardized forensic finding dict with honest optional confidence."""
    return {
        'detection_type': detection_type,
        'status': status,
        'severity': severity,
        'title': title[:160],
        'confidence': round(float(confidence), 2) if confidence is not None else None,
        'description': description,
        'algorithm_output': algorithm_output or {},
        'evidence_reference': evidence_reference[:255],
        'bounding_box': bounding_box,
    }
