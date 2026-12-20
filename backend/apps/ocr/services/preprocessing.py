"""Image and PDF preprocessing utilities using PyMuPDF, OpenCV, and Pillow."""

import io
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.documents.storage import private_document_storage


class OCRProcessingError(Exception):
    """Raised when a document cannot be decoded or preprocessed safely."""


def _save_processed_page(bgr_image: np.ndarray, job_id, page_num: int) -> str:
    """Persist processed page image separately under PRIVATE_MEDIA_ROOT/processed/."""
    base_root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
    rel_dir = Path('processed') / str(job_id)
    out_dir = (base_root / rel_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f'page_{page_num}.png'
    out_path = out_dir / filename
    cv2.imwrite(str(out_path), bgr_image)
    return str(rel_dir / filename).replace('\\', '/')


def _resize_for_ocr(bgr_image: np.ndarray) -> np.ndarray:
    """Ensure image resolution is high enough for small text without exceeding memory bounds."""
    h, w = bgr_image.shape[:2]
    if h == 0 or w == 0:
        raise OCRProcessingError('Image has zero dimensions.')

    if w < 1400:
        scale = 1400.0 / float(w)
        bgr_image = cv2.resize(bgr_image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    elif max(h, w) > 2600:
        scale = 2600.0 / float(max(h, w))
        bgr_image = cv2.resize(bgr_image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return bgr_image


def _deskew_small_angle(bgr_image: np.ndarray) -> np.ndarray:
    """Correct skew within [-28, +28] degrees using median line angle without clipping corners."""
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150, apertureSize=3)
    h, w = bgr_image.shape[:2]

    # Prefer median angle of long near-horizontal text/border segments (robust on tilted photos)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180.0,
        threshold=100,
        minLineLength=max(80, int(w * 0.16)),
        maxLineGap=20,
    )
    angles = []
    if lines is not None:
        for seg in lines:
            x1, y1, x2, y2 = np.asarray(seg).reshape(4)
            if abs(x2 - x1) < 10:
                continue
            deg = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
            if -28.0 <= deg <= 28.0:
                angles.append(deg)

    if len(angles) >= 3:
        angle = float(np.median(angles))
    else:
        thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 200:
            return bgr_image
        rect_angle = cv2.minAreaRect(coords)[-1]
        angle = -(90 + rect_angle) if rect_angle < -45 else -rect_angle
        if abs(angle) > 12.0:
            return bgr_image

    if abs(angle) < 1.0 or abs(angle) > 28.0:
        return bgr_image

    center = (w / 2.0, h / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    # Expand output canvas so tilted document corners (like bottom MRZ) are never clipped
    cos_a = abs(matrix[0, 0])
    sin_a = abs(matrix[0, 1])
    new_w = int((h * sin_a) + (w * cos_a))
    new_h = int((h * cos_a) + (w * sin_a))
    matrix[0, 2] += (new_w / 2.0) - center[0]
    matrix[1, 2] += (new_h / 2.0) - center[1]
    return cv2.warpAffine(
        bgr_image,
        matrix,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def preprocess_page(bgr_image: np.ndarray, job_id=None, page_num: int = 1) -> dict:
    """Apply non-destructive OpenCV preprocessing and return enhanced variants."""
    resized = _resize_for_ocr(bgr_image)
    deskewed = _deskew_small_angle(resized)

    # Gentle denoise + LAB CLAHE contrast enhancement preserving color for PP-OCRv4
    denoised = cv2.bilateralFilter(deskewed, d=5, sigmaColor=40, sigmaSpace=40)
    lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_chan)
    enhanced_bgr = cv2.cvtColor(cv2.merge((l_enhanced, a_chan, b_chan)), cv2.COLOR_LAB2BGR)

    # Secondary grayscale + adaptive threshold variant for low-contrast scans
    gray = cv2.cvtColor(enhanced_bgr, cv2.COLOR_BGR2GRAY)
    adaptive = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )
    adaptive_bgr = cv2.cvtColor(adaptive, cv2.COLOR_GRAY2BGR)

    processed_rel_path = _save_processed_page(enhanced_bgr, job_id, page_num) if job_id else ''

    h, w = enhanced_bgr.shape[:2]
    return {
        'page_num': page_num,
        'width': int(w),
        'height': int(h),
        'deskewed_bgr': deskewed,
        'enhanced_bgr': enhanced_bgr,
        'adaptive_bgr': adaptive_bgr,
        'processed_rel_path': processed_rel_path,
    }


def load_document_pages(document) -> list[np.ndarray]:
    """Read a private document and decode image/PDF pages into BGR numpy arrays."""
    try:
        with private_document_storage.open_file(document.file_path) as fh:
            raw_bytes = fh.read()
    except FileNotFoundError as exc:
        raise OCRProcessingError('Stored document file could not be accessed.') from exc

    if not raw_bytes:
        raise OCRProcessingError('Document file is empty.')

    max_pages = getattr(settings, 'OCR_MAX_PAGES', 10)
    mime = (document.mime_type or '').lower()

    if mime == 'application/pdf':
        try:
            pdf = pymupdf.open(stream=raw_bytes, filetype='pdf')
        except Exception as exc:
            raise OCRProcessingError('PDF document is corrupted or unreadable.') from exc

        if pdf.is_encrypted:
            raise OCRProcessingError('Encrypted PDF documents cannot be processed automatically.')
        if pdf.page_count == 0:
            raise OCRProcessingError('PDF document contains zero pages.')

        pages = []
        matrix = pymupdf.Matrix(200.0 / 72.0, 200.0 / 72.0)
        for idx in range(min(pdf.page_count, max_pages)):
            page = pdf.load_page(idx)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            pages.append(bgr)
        pdf.close()
        return pages

    try:
        with Image.open(io.BytesIO(raw_bytes)) as pil_img:
            transposed = ImageOps.exif_transpose(pil_img)
            rgb = transposed.convert('RGB')
            arr = np.array(rgb)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise OCRProcessingError('Image document is corrupted or unreadable.') from exc

    return [cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)]
