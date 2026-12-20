"""Input validation, EXIF orientation normalization, and safe resizing for face images."""

from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .exceptions import FaceInvalidInputError

ALLOWED_FORMATS = {'JPEG', 'JPG', 'PNG', 'WEBP'}


def decode_image_bytes_to_bgr(raw_bytes: bytes, *, max_dim: int = 1600) -> tuple[np.ndarray, dict]:
    """Decode raw bytes safely into an EXIF-oriented BGR uint8 array without mutating source files."""
    if not raw_bytes:
        raise FaceInvalidInputError('Input image data is empty.')
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or '').upper()
            if fmt not in ALLOWED_FORMATS:
                raise FaceInvalidInputError(f'Unsupported image format: {fmt or "UNKNOWN"}. Allowed: JPEG, PNG, WEBP.')
            oriented = ImageOps.exif_transpose(img).convert('RGB')
            rgb = np.asarray(oriented, dtype=np.uint8)
    except FaceInvalidInputError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise FaceInvalidInputError(f'Unable to decode input image: {exc}') from exc

    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    orig_h, orig_w = bgr.shape[:2]
    if min(orig_h, orig_w) < 32:
        raise FaceInvalidInputError(f'Image resolution too small ({orig_w}x{orig_h}).')

    scale = 1.0
    if max_dim > 0 and max(orig_h, orig_w) > max_dim:
        scale = float(max_dim) / float(max(orig_h, orig_w))
        bgr = cv2.resize(bgr, (max(32, int(round(orig_w * scale))), max(32, int(round(orig_h * scale)))), interpolation=cv2.INTER_AREA)

    return bgr, {
        'format': 'JPEG' if fmt == 'JPG' else fmt,
        'original_size': [int(orig_w), int(orig_h)],
        'working_size': [int(bgr.shape[1]), int(bgr.shape[0])],
        'scale': round(scale, 4),
    }


def load_bgr_from_path(path: str | Path, *, max_dim: int = 1600) -> tuple[np.ndarray, dict]:
    p = Path(path)
    if not p.is_file():
        raise FaceInvalidInputError(f'Image file not found: {p}')
    return decode_image_bytes_to_bgr(p.read_bytes(), max_dim=max_dim)


def normalize_aligned_face_colors(face_bgr: np.ndarray) -> np.ndarray:
    """Gentle lighting stabilization on luminance channel only (never alters facial geometry or identity)."""
    if face_bgr is None or face_bgr.size == 0:
        raise FaceInvalidInputError('Empty face crop passed to color normalization.')
    lab = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(4, 4))
    l_norm = clahe.apply(l_ch)
    # Soft 70/30 blend so original tones remain natural for embedding extraction
    l_blend = cv2.addWeighted(l_ch, 0.70, l_norm, 0.30, 0.0)
    return cv2.cvtColor(cv2.merge((l_blend, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
