"""Multi-layer document upload validation (size, extension, magic bytes, Pillow check)."""

import io
import os
import re

from django.conf import settings
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

PDF_MAGIC = b'%PDF-'
JPEG_MAGIC = b'\xff\xd8\xff'
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'

EXTENSION_TO_MIME = {
    '.pdf': 'application/pdf',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
}


def sanitize_original_filename(raw_name: str) -> str:
    """Strip directory components and unsafe characters from client filenames."""
    base = os.path.basename(str(raw_name or 'document')).strip()
    cleaned = re.sub(r'[^A-Za-z0-9._ -]', '_', base)
    return (cleaned or 'document')[:255]


def validate_uploaded_document(uploaded_file) -> tuple[str, str, str]:
    """Validate uploaded file bytes and return (detected_mime, canonical_ext, safe_filename)."""
    if uploaded_file is None:
        raise ValidationError({'document': 'No document file was provided.'})

    if uploaded_file.size <= 0:
        raise ValidationError({'document': 'Uploaded file is empty.'})

    max_bytes = getattr(settings, 'MAX_DOCUMENT_UPLOAD_SIZE', 10 * 1024 * 1024)
    if uploaded_file.size > max_bytes:
        max_mb = round(max_bytes / (1024 * 1024), 1)
        raise ValidationError({'document': f'File exceeds the maximum allowed size of {max_mb} MB.'})

    safe_filename = sanitize_original_filename(getattr(uploaded_file, 'name', 'document'))
    _, raw_ext = os.path.splitext(safe_filename)
    ext = raw_ext.lower()

    allowed_exts = getattr(settings, 'ALLOWED_DOCUMENT_EXTENSIONS', {'.pdf', '.jpg', '.jpeg', '.png'})
    if ext not in allowed_exts:
        raise ValidationError(
            {'document': 'Unsupported file extension. Only PDF, JPG, JPEG, and PNG are allowed.'}
        )

    uploaded_file.seek(0)
    header = uploaded_file.read(16)
    uploaded_file.seek(0)

    if ext == '.pdf':
        if not header.startswith(PDF_MAGIC):
            raise ValidationError({'document': 'Invalid file signature. File is not a valid PDF document.'})
        detected_mime = 'application/pdf'
        canonical_ext = '.pdf'
    else:
        if header.startswith(JPEG_MAGIC):
            expected_format = 'JPEG'
        elif header.startswith(PNG_MAGIC):
            expected_format = 'PNG'
        else:
            raise ValidationError(
                {'document': 'Invalid file signature. File bytes do not match a valid JPEG or PNG image.'}
            )

        raw_bytes = uploaded_file.read()
        uploaded_file.seek(0)
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img.verify()
                if img.format != expected_format:
                    raise ValidationError({'document': 'Image format mismatch detected.'})
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise ValidationError({'document': 'Corrupted or invalid image file.'}) from exc

        if expected_format == 'JPEG' and ext not in {'.jpg', '.jpeg'}:
            raise ValidationError({'document': 'File extension does not match JPEG image signature.'})
        if expected_format == 'PNG' and ext != '.png':
            raise ValidationError({'document': 'File extension does not match PNG image signature.'})

        detected_mime = 'image/jpeg' if expected_format == 'JPEG' else 'image/png'
        canonical_ext = '.jpg' if expected_format == 'JPEG' else '.png'

    allowed_mimes = getattr(settings, 'ALLOWED_DOCUMENT_MIME_TYPES', {'application/pdf', 'image/jpeg', 'image/png'})
    if detected_mime not in allowed_mimes:
        raise ValidationError({'document': 'Unsupported MIME type.'})

    return detected_mime, canonical_ext, safe_filename
