"""Sensitive identifier masking helpers for Screening Reports, PDFs, and JSON exports."""

from __future__ import annotations

import re

SENSITIVE_FIELD_NAMES = {
    'document_number',
    'passport_number',
    'visa_number',
    'aadhaar_number',
    'id_number',
    'licence_number',
    'license_number',
    'mrz_line_1',
    'mrz_line_2',
    'mrz_line_3',
}


def mask_identifier(raw: str | None, *, visible_tail: int = 4) -> str:
    """Mask an identity/document number while keeping the trailing digits for officer cross-reference."""
    val = str(raw or '').strip()
    if not val:
        return ''
    # If already masked (e.g. XXXX XXXX 1234), preserve safe mask format
    compact = re.sub(r'\s+', '', val)
    if re.match(r'^[X•*]{4,}\d{3,4}$', compact, re.IGNORECASE):
        return f'XXXX XXXX {compact[-4:]}'
    if len(compact) <= visible_tail:
        return '•' * len(compact)
    # 12-digit Aadhaar style
    if re.match(r'^\d{12}$', compact):
        return f'XXXX XXXX {compact[-4:]}'
    return f"{'•' * max(4, len(compact) - visible_tail)}{compact[-visible_tail:]}"


def mask_mrz_line(line: str | None) -> str:
    """Redact document number portion in MRZ line while preserving format visibility."""
    val = str(line or '').strip()
    if not val:
        return ''
    if len(val) <= 10:
        return '•' * len(val)
    return f'{val[:5]}{"•" * max(4, len(val) - 9)}{val[-4:]}'


def sanitize_ocr_field_value(field_name: str, raw_value: str | None) -> str:
    """Return masked value for sensitive fields, original safe text otherwise."""
    fname = str(field_name or '').lower()
    if fname.startswith('mrz_line_'):
        return mask_mrz_line(raw_value)
    if fname in SENSITIVE_FIELD_NAMES:
        return mask_identifier(raw_value)
    return str(raw_value or '')


def safe_filename_token(raw: str | None, fallback: str = 'CASE') -> str:
    """Strip unsafe path/header characters for Content-Disposition filenames."""
    cleaned = re.sub(r'[^A-Za-z0-9_-]+', '_', str(raw or '')).strip('_')
    return (cleaned or fallback)[:48]
