"""Watchlist normalization, identifier hashing, masking, and conservative cross-check engine."""

from __future__ import annotations

import difflib
import hashlib
import re
from decimal import Decimal

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.ocr.models import ExtractedField, OCRResult
from apps.reports.services.masking import mask_identifier
from apps.screenings.models import Screening

from .models import (
    WatchlistEntry,
    WatchlistMatch,
    WatchlistMatchType,
    WatchlistStatus,
)

APPROX_NAME_THRESHOLD = 0.86


def normalize_name(value: str | None) -> str:
    cleaned = re.sub(r'[^A-Za-z0-9\s]+', ' ', str(value or '').upper())
    return re.sub(r'\s+', ' ', cleaned).strip()


def normalize_identifier(value: str | None) -> str:
    return re.sub(r'[^A-Za-z0-9]+', '', str(value or '').upper())


def hash_document_number(value: str | None) -> str:
    norm = normalize_identifier(value)
    if not norm:
        return ''
    return hashlib.sha256(f'verishield-wl:{norm}'.encode('utf-8')).hexdigest()


def mask_watchlist_doc_number(value: str | None) -> str:
    norm = normalize_identifier(value)
    if not norm:
        return ''
    return mask_identifier(norm, visible_tail=4)


def _extract_screening_identifiers_and_name(screening: Screening) -> tuple[set[str], str]:
    doc_nums: set[str] = set()
    if screening.document and screening.document.document_number:
        doc_nums.add(normalize_identifier(screening.document.document_number))

    ocr = (
        OCRResult.objects.filter(document=screening.document, job__user=screening.user)
        .order_by('-created_at')
        .first()
    )
    full_name = ''
    if ocr is not None:
        fields = {
            f.field_name: (f.extracted_value or '').strip()
            for f in ExtractedField.objects.filter(ocr_result=ocr)
        }
        for key in ('document_number', 'passport_number', 'visa_number', 'aadhaar_number', 'id_number', 'license_number', 'licence_number'):
            if fields.get(key):
                doc_nums.add(normalize_identifier(fields[key]))
        if fields.get('full_name'):
            full_name = fields['full_name']
        elif fields.get('given_names') or fields.get('surname'):
            full_name = f"{fields.get('given_names', '')} {fields.get('surname', '')}".strip()

    doc_nums.discard('')
    return doc_nums, full_name


def check_screening_against_watchlist(
    *,
    screening: Screening,
    user,
    request=None,
) -> list[WatchlistMatch]:
    """Cross-check a screening's extracted identifiers and name against active WatchlistEntry records.

    Matching rules:
      1. EXACT_IDENTIFIER_MATCH: SHA-256 hash matches an active entry's document identifier hash.
      2. APPROXIMATE_NAME_MATCH: SequenceMatcher >= 0.86 on normalized names (explicitly advisory only —
         never treated as confirmed identity match).
    Does NOT trigger automatic adverse decisions; officer review is always required.
    """
    doc_nums, subject_name = _extract_screening_identifiers_and_name(screening)
    norm_subject = normalize_name(subject_name)
    doc_hashes = {hash_document_number(dn) for dn in doc_nums if dn}
    doc_hashes.discard('')

    active_entries = list(
        WatchlistEntry.objects.filter(user=user, status=WatchlistStatus.ACTIVE)
    )
    matches: list[WatchlistMatch] = []

    for entry in active_entries:
        # 1. Exact identifier hash match
        if entry.document_number_hash and entry.document_number_hash in doc_hashes:
            obj, _ = WatchlistMatch.objects.update_or_create(
                screening=screening,
                watchlist_entry=entry,
                match_type=WatchlistMatchType.EXACT_IDENTIFIER_MATCH,
                defaults={
                    'user': user,
                    'matched_field': 'document_number',
                    'similarity_score': Decimal('1.0000'),
                    'explanation': (
                        f'Exact normalized document identifier match against active watchlist entry '
                        f'{entry.watchlist_id} ({entry.document_number_masked}). '
                        'Mandatory officer verification required before any administrative decision.'
                    ),
                },
            )
            matches.append(obj)
            continue

        # 2. Approximate name match ONLY when identifier didn't match (explicitly labeled non-definitive)
        if norm_subject and entry.normalized_name:
            ratio = difflib.SequenceMatcher(None, norm_subject, entry.normalized_name).ratio()
            if ratio >= APPROX_NAME_THRESHOLD:
                obj, _ = WatchlistMatch.objects.update_or_create(
                    screening=screening,
                    watchlist_entry=entry,
                    match_type=WatchlistMatchType.APPROXIMATE_NAME_MATCH,
                    defaults={
                        'user': user,
                        'matched_field': 'full_name',
                        'similarity_score': Decimal(f'{ratio:.4f}'),
                        'explanation': (
                            f'Approximate name similarity ({ratio:.2f}) against active watchlist entry '
                            f'{entry.watchlist_id} ({entry.subject_name}). '
                            'Name similarity alone does NOT establish an identity match; manual officer review is required.'
                        ),
                    },
                )
                matches.append(obj)

    record_audit_event(
        AuditEventType.WATCHLIST_CHECK_RUN,
        user=user,
        entity_type='screening',
        entity_id=str(screening.id),
        request=request,
        metadata={
            'screening_id': str(screening.id),
            'active_entries_checked': len(active_entries),
            'match_count': len(matches),
            'exact_match_count': sum(1 for m in matches if m.match_type == WatchlistMatchType.EXACT_IDENTIFIER_MATCH),
        },
    )
    return matches
