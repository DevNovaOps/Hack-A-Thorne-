"""Strict input validation and preprocessing helpers for AI forensic inference."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from ..errors import InvalidInputError, UnsupportedFormatError

SUPPORTED_IMAGE_FORMATS = {'JPEG', 'JPG', 'PNG', 'PDF_RENDERED_PAGE'}


def normalize_format_label(fmt: str | None) -> str:
    val = (fmt or '').strip().upper().replace('IMAGE/', '')
    if val == 'JPG':
        return 'JPEG'
    return val


def load_rgb_image_from_bytes(raw_bytes: bytes, declared_format: str | None = None) -> Tuple[np.ndarray, str]:
    """Decode raw image bytes safely into an RGB uint8 HxWx3 numpy array."""
    if not raw_bytes:
        raise InvalidInputError('Input image byte buffer is empty.')

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            detected_fmt = normalize_format_label(img.format or declared_format)
            if detected_fmt not in SUPPORTED_IMAGE_FORMATS:
                raise UnsupportedFormatError(f'Unsupported image format for AI inference: {detected_fmt or "UNKNOWN"}')
            oriented = ImageOps.exif_transpose(img).convert('RGB')
            rgb = np.asarray(oriented, dtype=np.uint8)
    except UnsupportedFormatError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidInputError(f'Unable to decode input image: {exc}') from exc

    validate_rgb_array(rgb)
    return rgb, detected_fmt


def load_rgb_image_from_path(path: str | Path) -> Tuple[np.ndarray, str]:
    """Read an image file from disk without modifying the original file."""
    p = Path(path)
    if not p.is_file():
        raise InvalidInputError(f'Image file does not exist: {p}')
    return load_rgb_image_from_bytes(p.read_bytes(), declared_format=p.suffix.lstrip('.'))


def validate_rgb_array(image_rgb: np.ndarray) -> None:
    """Validate that input is a non-empty 3-channel uint8 RGB array."""
    if not isinstance(image_rgb, np.ndarray):
        raise InvalidInputError('Input must be a numpy ndarray.')
    if image_rgb.ndim != 3 or image_rgb.shape[2] != 3:
        raise InvalidInputError(f'Expected HxWx3 RGB array, received shape {image_rgb.shape}.')
    h, w = image_rgb.shape[:2]
    if h < 16 or w < 16:
        raise InvalidInputError(f'Input image is too small for forensic analysis ({w}x{h}; minimum 16x16).')
    if image_rgb.dtype != np.uint8:
        raise InvalidInputError(f'Expected uint8 image dtype, received {image_rgb.dtype}.')


def resize_for_inference(image_rgb: np.ndarray, max_dim: int = 1600) -> Tuple[np.ndarray, float]:
    """Downscale overly large images preserving aspect ratio; never upscale small images."""
    validate_rgb_array(image_rgb)
    h, w = image_rgb.shape[:2]
    longest = max(h, w)
    if max_dim <= 0 or longest <= max_dim:
        return image_rgb, 1.0
    scale = float(max_dim) / float(longest)
    new_w = max(16, int(round(w * scale)))
    new_h = max(16, int(round(h * scale)))
    resized = cv2.resize(image_rgb, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return resized, scale
