"""Deterministic document validation engine (format, dates, MRZ, cross-field consistency)."""

import re
from datetime import date, datetime

from django.db import transaction
from django.db.models import Max

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.documents.models import Document, DocumentType
from apps.ocr.models import ClassificationStatus, ExtractedField, FieldExtractionStatus, FieldValidationStatus, OCRResult
from apps.ocr.services.nationality import compare_nationalities
from apps.screenings.models import Screening, ScreeningStatus
from apps.validation.models import DocumentValidationResult, ValidationSeverity, ValidationStatus

REQUIRED_FIELDS_BY_TYPE = {
    DocumentType.PASSPORT: ['full_name', 'document_number', 'date_of_birth', 'expiry_date'],
    DocumentType.VISA: ['document_number', 'full_name', 'expiry_date'],
    DocumentType.NATIONAL_ID: ['document_number', 'full_name', 'date_of_birth'],
    DocumentType.AADHAAR: ['full_name', 'date_of_birth', 'gender'],
    DocumentType.DRIVING_LICENSE: ['document_number', 'full_name', 'date_of_birth', 'expiry_date'],
    DocumentType.PERMIT: ['document_number', 'full_name'],
    DocumentType.TRAVEL_AUTHORIZATION: ['document_number', 'full_name'],
    DocumentType.OTHER: ['document_number', 'full_name'],
}

DATE_FORMATS = (
    '%Y-%m-%d',
    '%Y/%m/%d',
    '%d %b %Y',
    '%d %B %Y',
    '%d/%m/%Y',
    '%d-%m-%Y',
    '%d.%m.%Y',
    '%b %d %Y',
    '%B %d %Y',
    '%d %b %y',
)


def parse_flexible_date(raw: str | None) -> date | None:
    """Parse common document date formats into a Python date, or return None."""
    if not raw:
        return None
    cleaned = re.sub(r'\s+', ' ', str(raw).strip().upper().replace(',', ''))
    # Handle OCR spacing inside 3-letter month like 'OC T' -> try compacting single split
    cleaned = re.sub(r'\b([A-Z]{2})\s+([A-Z])\b', r'\1\2', cleaned)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def _normalize_name(val: str) -> str:
    tokens = re.findall(r'[A-Z0-9]+', str(val or '').upper())
    return ' '.join(tokens)


def _normalize_doc_num(val: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', str(val or '').upper())


def _normalize_sex(val: str) -> str:
    cleaned = re.sub(r'[^A-Z]', '', str(val or '').upper())
    if cleaned in {'M', 'MALE'}:
        return 'M'
    if cleaned in {'F', 'FEMALE'}:
        return 'F'
    if cleaned in {'X', 'UNSPECIFIED', 'OTHER'}:
        return 'X'
    return cleaned


def validate_document_ocr(document, user, ocr_result: OCRResult | None = None, request=None) -> list[DocumentValidationResult]:
    """Run all validation rules against the latest (or given) OCRResult and persist findings."""
    if ocr_result is None:
        ocr_result = (
            OCRResult.objects.filter(document=document)
            .select_related('job')
            .order_by('-created_at')
            .first()
        )

    last_ver = (
        DocumentValidationResult.objects.filter(document=document).aggregate(max_v=Max('version')).get('max_v') or 0
    )
    version = last_ver + 1
    screening = Screening.objects.filter(document=document, user=user).order_by('-created_at').first()

    if ocr_result is None:
        findings = [
            {
                'rule_id': 'OCR_PREREQUISITE',
                'rule_label': 'OCR Extraction Availability',
                'validation_status': ValidationStatus.NEEDS_REVIEW,
                'severity': ValidationSeverity.HIGH,
                'explanation': 'No OCR extraction result exists yet for this document. Run OCR before validation.',
                'related_field': '',
                'evidence': {},
            }
        ]
        return _persist_findings(document, ocr_result, screening, user, version, findings, request)

    fields_qs = list(ExtractedField.objects.filter(ocr_result=ocr_result))
    fields_by_name = {f.field_name: f for f in fields_qs}
    if ocr_result.document_subtype == 'AADHAAR' or ocr_result.detected_document_type == DocumentType.AADHAAR:
        effective_type = DocumentType.AADHAAR
    elif ocr_result.classification_status == 'CLASSIFIED' and ocr_result.detected_document_type != DocumentType.OTHER:
        effective_type = ocr_result.detected_document_type
    elif document.document_type != DocumentType.OTHER:
        effective_type = document.document_type
    else:
        effective_type = ocr_result.detected_document_type
    mrz = {} if effective_type == DocumentType.AADHAAR else (ocr_result.mrz_data or {})

    findings = []

    # A. Required fields check
    req_keys = REQUIRED_FIELDS_BY_TYPE.get(effective_type, REQUIRED_FIELDS_BY_TYPE[DocumentType.OTHER])
    missing = [
        k for k in req_keys
        if not fields_by_name.get(k) or not (fields_by_name[k].extracted_value or '').strip()
    ]
    if not missing:
        findings.append(
            {
                'rule_id': 'REQ_FIELDS_CHECK',
                'rule_label': 'Mandatory Fields Presence',
                'validation_status': ValidationStatus.PASS,
                'severity': ValidationSeverity.LOW,
                'explanation': f'All {len(req_keys)} required fields for {effective_type} were extracted.',
                'related_field': '',
                'evidence': {'checked_fields': req_keys},
            }
        )
    else:
        findings.append(
            {
                'rule_id': 'REQ_FIELDS_CHECK',
                'rule_label': 'Mandatory Fields Presence',
                'validation_status': ValidationStatus.FAIL if len(missing) >= 2 else ValidationStatus.NEEDS_REVIEW,
                'severity': ValidationSeverity.HIGH if len(missing) >= 2 else ValidationSeverity.MEDIUM,
                'explanation': f"Missing required {effective_type} field(s): {', '.join(missing)}. Requires manual review.",
                'related_field': missing[0],
                'evidence': {'missing_fields': missing},
            }
        )

    # B. Date validation (expiry & chronology)
    expiry_raw = (fields_by_name.get('expiry_date').extracted_value if fields_by_name.get('expiry_date') else '') or mrz.get('expiry_date')
    issue_raw = fields_by_name.get('issue_date').extracted_value if fields_by_name.get('issue_date') else ''
    dob_raw = (fields_by_name.get('date_of_birth').extracted_value if fields_by_name.get('date_of_birth') else '') or mrz.get('date_of_birth')

    expiry_dt = parse_flexible_date(expiry_raw)
    issue_dt = parse_flexible_date(issue_raw)
    dob_dt = parse_flexible_date(dob_raw)
    today = date.today()

    if not expiry_raw:
        findings.append(
            {
                'rule_id': 'DATE_EXPIRY_CHECK',
                'rule_label': 'Expiry Date Verification',
                'validation_status': ValidationStatus.NEEDS_REVIEW if effective_type not in {DocumentType.NATIONAL_ID, DocumentType.AADHAAR} else ValidationStatus.NOT_APPLICABLE,
                'severity': ValidationSeverity.MEDIUM if effective_type not in {DocumentType.NATIONAL_ID, DocumentType.AADHAAR} else ValidationSeverity.LOW,
                'explanation': (
                    f'{effective_type} documents do not carry an expiry date.'
                    if effective_type in {DocumentType.NATIONAL_ID, DocumentType.AADHAAR}
                    else 'Expiry date could not be detected from the document.'
                ),
                'related_field': 'expiry_date',
                'evidence': {},
            }
        )
    elif expiry_dt is None:
        findings.append(
            {
                'rule_id': 'DATE_EXPIRY_CHECK',
                'rule_label': 'Expiry Date Verification',
                'validation_status': ValidationStatus.NEEDS_REVIEW,
                'severity': ValidationSeverity.MEDIUM,
                'explanation': f'Extracted expiry value "{expiry_raw}" could not be parsed as a valid calendar date.',
                'related_field': 'expiry_date',
                'evidence': {'raw_value': expiry_raw},
            }
        )
    elif expiry_dt < today:
        findings.append(
            {
                'rule_id': 'DATE_EXPIRY_CHECK',
                'rule_label': 'Expiry Date Verification',
                'validation_status': ValidationStatus.FAIL,
                'severity': ValidationSeverity.HIGH,
                'explanation': f'Document expiry date ({expiry_dt.isoformat()}) is in the past; requires manual review.',
                'related_field': 'expiry_date',
                'evidence': {'parsed_expiry': expiry_dt.isoformat(), 'reference_date': today.isoformat()},
            }
        )
    else:
        findings.append(
            {
                'rule_id': 'DATE_EXPIRY_CHECK',
                'rule_label': 'Expiry Date Verification',
                'validation_status': ValidationStatus.PASS,
                'severity': ValidationSeverity.LOW,
                'explanation': f'Document expiry date ({expiry_dt.isoformat()}) is valid and in the future.',
                'related_field': 'expiry_date',
                'evidence': {'parsed_expiry': expiry_dt.isoformat()},
            }
        )

    # Chronology consistency
    chronology_errors = []
    if dob_dt and dob_dt >= today:
        chronology_errors.append('Date of birth is not in the past.')
    if issue_dt and expiry_dt and issue_dt > expiry_dt:
        chronology_errors.append('Issue date occurs after expiry date.')
    if dob_dt and issue_dt and dob_dt >= issue_dt:
        chronology_errors.append('Date of birth is not earlier than issue date.')

    if chronology_errors:
        findings.append(
            {
                'rule_id': 'DATE_CHRONOLOGY_CHECK',
                'rule_label': 'Date Chronology Consistency',
                'validation_status': ValidationStatus.FAIL,
                'severity': ValidationSeverity.HIGH,
                'explanation': ' '.join(chronology_errors) + ' Flagged as inconsistency for review.',
                'related_field': 'issue_date',
                'evidence': {
                    'dob': dob_dt.isoformat() if dob_dt else None,
                    'issue_date': issue_dt.isoformat() if issue_dt else None,
                    'expiry_date': expiry_dt.isoformat() if expiry_dt else None,
                },
            }
        )
    elif dob_dt or issue_dt or expiry_dt:
        findings.append(
            {
                'rule_id': 'DATE_CHRONOLOGY_CHECK',
                'rule_label': 'Date Chronology Consistency',
                'validation_status': ValidationStatus.PASS,
                'severity': ValidationSeverity.LOW,
                'explanation': 'Parsed birth, issue, and expiry dates are chronologically consistent.',
                'related_field': 'date_of_birth',
                'evidence': {},
            }
        )
    else:
        findings.append(
            {
                'rule_id': 'DATE_CHRONOLOGY_CHECK',
                'rule_label': 'Date Chronology Consistency',
                'validation_status': ValidationStatus.NEEDS_REVIEW,
                'severity': ValidationSeverity.MEDIUM,
                'explanation': 'Insufficient valid dates extracted to verify chronological consistency.',
                'related_field': 'date_of_birth',
                'evidence': {},
            }
        )

    # C. Document number / masked identifier format
    doc_num_raw = (fields_by_name.get('document_number').extracted_value if fields_by_name.get('document_number') else '') or mrz.get('document_number', '')
    doc_num_clean = _normalize_doc_num(doc_num_raw)
    if effective_type == DocumentType.AADHAAR:
        if doc_num_raw and re.match(r'^(?:X{4}\s?X{4}\s?\d{4}|\d{12})$', doc_num_raw.strip(), re.IGNORECASE):
            findings.append(
                {
                    'rule_id': 'DOC_NUMBER_FORMAT',
                    'rule_label': 'Masked Aadhaar Identifier',
                    'validation_status': ValidationStatus.PASS,
                    'severity': ValidationSeverity.LOW,
                    'explanation': 'Aadhaar identifier format verified and masked for privacy.',
                    'related_field': 'document_number',
                    'evidence': {'masked': True},
                }
            )
        else:
            findings.append(
                {
                    'rule_id': 'DOC_NUMBER_FORMAT',
                    'rule_label': 'Masked Aadhaar Identifier',
                    'validation_status': ValidationStatus.NEEDS_REVIEW,
                    'severity': ValidationSeverity.LOW,
                    'explanation': 'Aadhaar identifier was not clearly detected or could not be verified.',
                    'related_field': 'document_number',
                    'evidence': {},
                }
            )
    elif not doc_num_clean:
        findings.append(
            {
                'rule_id': 'DOC_NUMBER_FORMAT',
                'rule_label': 'Document Number Format',
                'validation_status': ValidationStatus.NEEDS_REVIEW,
                'severity': ValidationSeverity.MEDIUM,
                'explanation': 'Document number was not detected.',
                'related_field': 'document_number',
                'evidence': {},
            }
        )
    elif not re.match(r'^[A-Z0-9]{5,20}$', doc_num_clean):
        findings.append(
            {
                'rule_id': 'DOC_NUMBER_FORMAT',
                'rule_label': 'Document Number Format',
                'validation_status': ValidationStatus.FAIL,
                'severity': ValidationSeverity.MEDIUM,
                'explanation': f'Document number "{doc_num_raw}" does not match expected alphanumeric length/format (5-20 chars).',
                'related_field': 'document_number',
                'evidence': {'raw_value': doc_num_raw},
            }
        )
    else:
        findings.append(
            {
                'rule_id': 'DOC_NUMBER_FORMAT',
                'rule_label': 'Document Number Format',
                'validation_status': ValidationStatus.PASS,
                'severity': ValidationSeverity.LOW,
                'explanation': f'Document number "{doc_num_clean}" matches standard alphanumeric format rules.',
                'related_field': 'document_number',
                'evidence': {'normalized_value': doc_num_clean},
            }
        )

    # D. MRZ structure and check-digit validation (ONLY for MRZ-bearing document types)
    if effective_type != DocumentType.AADHAAR and mrz.get('detected'):
        mrz_checks = mrz.get('checks') or []
        if mrz.get('malformed'):
            findings.append(
                {
                    'rule_id': 'MRZ_STRUCTURE_CHECK',
                    'rule_label': 'MRZ Structure & Check Digits',
                    'validation_status': ValidationStatus.FAIL,
                    'severity': ValidationSeverity.HIGH,
                    'explanation': 'Machine Readable Zone structure is malformed or incomplete; requires manual review.',
                    'related_field': 'mrz_line_1',
                    'evidence': {
                        'format': mrz.get('format'),
                        'valid': False,
                        'checks': mrz_checks,
                    },
                }
            )
        else:
            cd = mrz.get('check_digits') or {}
            failed_checks = [c['field'] for c in mrz_checks if c.get('status') == 'FAIL']
            if not failed_checks:
                failed_checks = [
                    k for k in ('document_number_valid', 'dob_valid', 'expiry_valid', 'optional_data_valid', 'composite_valid')
                    if cd.get(k) is False
                ]
            if failed_checks:
                findings.append(
                    {
                        'rule_id': 'MRZ_STRUCTURE_CHECK',
                        'rule_label': 'MRZ Structure & Check Digits',
                        'validation_status': ValidationStatus.FAIL,
                        'severity': ValidationSeverity.HIGH,
                        'explanation': f"MRZ check-digit verification failed ({', '.join(failed_checks)}). Indicates OCR error or structural inconsistency requiring review.",
                        'related_field': 'mrz_line_2',
                        'evidence': {
                            'valid': False,
                            'checks': mrz_checks,
                            'check_digits': cd,
                            'format': mrz.get('format'),
                        },
                    }
                )
            else:
                findings.append(
                    {
                        'rule_id': 'MRZ_STRUCTURE_CHECK',
                        'rule_label': 'MRZ Structure & Check Digits',
                        'validation_status': ValidationStatus.PASS,
                        'severity': ValidationSeverity.LOW,
                        'explanation': f"ICAO {mrz.get('format')} MRZ check digits are structurally consistent (consistency check only; does not prove document authenticity).",
                        'related_field': 'mrz_line_2',
                        'evidence': {
                            'valid': bool(mrz.get('valid', True)),
                            'checks': mrz_checks,
                            'check_digits': cd,
                            'format': mrz.get('format'),
                        },
                    }
                )
    elif effective_type != DocumentType.AADHAAR:
        mrz_applicable = effective_type in {DocumentType.PASSPORT, DocumentType.VISA}
        findings.append(
            {
                'rule_id': 'MRZ_STRUCTURE_CHECK',
                'rule_label': 'MRZ Structure & Check Digits',
                'validation_status': ValidationStatus.WARNING if mrz_applicable else ValidationStatus.NOT_APPLICABLE,
                'severity': ValidationSeverity.MEDIUM if mrz_applicable else ValidationSeverity.LOW,
                'explanation': (
                    'No MRZ lines detected on a passport/visa document; manual MRZ verification required.'
                    if mrz_applicable
                    else f'MRZ is not required for {effective_type} documents.'
                ),
                'related_field': 'mrz_line_1',
                'evidence': {},
            }
        )

    # E. Cross-field consistency (Visual OCR vs MRZ) — report each field individually
    if effective_type != DocumentType.AADHAAR and mrz.get('detected') and not mrz.get('malformed'):
        comparisons = [
            ('CROSS_FIELD_MRZ_NAME', 'Visual vs MRZ Name', 'full_name', fields_by_name.get('full_name').extracted_value if fields_by_name.get('full_name') else '', mrz.get('full_name', ''), lambda vis, mrz_v: _normalize_name(vis) == _normalize_name(mrz_v), bool),
            ('CROSS_FIELD_MRZ_DOC_NUMBER', 'Visual vs MRZ Document Number', 'document_number', fields_by_name.get('document_number').extracted_value if fields_by_name.get('document_number') else '', mrz.get('document_number', ''), lambda vis, mrz_v: _normalize_doc_num(vis) == _normalize_doc_num(mrz_v), _normalize_doc_num),
            ('CROSS_FIELD_MRZ_DOB', 'Visual vs MRZ Date of Birth', 'date_of_birth', fields_by_name.get('date_of_birth').extracted_value if fields_by_name.get('date_of_birth') else '', mrz.get('date_of_birth', ''), lambda vis, mrz_v: (parse_flexible_date(vis) is not None and parse_flexible_date(vis) == parse_flexible_date(mrz_v)), lambda v: parse_flexible_date(v).isoformat() if parse_flexible_date(v) else ''),
            ('CROSS_FIELD_MRZ_SEX', 'Visual vs MRZ Sex', 'sex', (fields_by_name.get('sex').normalized_value or fields_by_name.get('sex').extracted_value) if fields_by_name.get('sex') else '', mrz.get('sex', ''), lambda vis, mrz_v: bool(_normalize_sex(vis) and _normalize_sex(vis) == _normalize_sex(mrz_v)), _normalize_sex),
            ('CROSS_FIELD_MRZ_EXPIRY', 'Visual vs MRZ Expiry Date', 'expiry_date', fields_by_name.get('expiry_date').extracted_value if fields_by_name.get('expiry_date') else '', mrz.get('expiry_date', ''), lambda vis, mrz_v: (parse_flexible_date(vis) is not None and parse_flexible_date(vis) == parse_flexible_date(mrz_v)), lambda v: parse_flexible_date(v).isoformat() if parse_flexible_date(v) else ''),
        ]
        # Dedicated ISO 3166-1 alpha-3 OCR-tolerant nationality comparison (preserves original OCR value)
        vis_nat = fields_by_name.get('nationality').extracted_value if fields_by_name.get('nationality') else ''
        mrz_nat = mrz.get('nationality', '')
        nat_cmp = compare_nationalities(vis_nat, mrz_nat)
        if nat_cmp['result'] == 'PASS':
            nat_status = ValidationStatus.PASS
            nat_sev = ValidationSeverity.LOW
        elif nat_cmp['result'] == 'FAIL':
            nat_status = ValidationStatus.FAIL
            nat_sev = ValidationSeverity.HIGH
        else:
            nat_status = ValidationStatus.NEEDS_REVIEW
            nat_sev = ValidationSeverity.LOW
        findings.append(
            {
                'rule_id': 'CROSS_FIELD_MRZ_NATIONALITY',
                'rule_label': 'Visual vs MRZ Nationality',
                'validation_status': nat_status,
                'severity': nat_sev,
                'explanation': nat_cmp['explanation'],
                'related_field': 'nationality',
                'evidence': {
                    'visual': vis_nat,
                    'mrz': mrz_nat,
                    'normalized_visual': nat_cmp['visual'].get('canonical_name'),
                    'normalized_visual_code': nat_cmp['visual'].get('normalized_code'),
                    'normalized_mrz': nat_cmp['mrz'].get('canonical_name'),
                    'normalized_mrz_code': nat_cmp['mrz'].get('normalized_code'),
                    'comparison_outcome': nat_cmp['result'],
                    'ocr_noise_warning': nat_cmp['ocr_noise_warning'],
                    'noise_tokens': nat_cmp['visual'].get('noise_tokens', []),
                },
            }
        )
        for rule_id, rule_label, rel_field, vis_val, mrz_val, match_fn, norm_fn in comparisons:
            vis_present = bool(norm_fn(vis_val)) if norm_fn is not bool else bool(_normalize_name(vis_val))
            mrz_present = bool(norm_fn(mrz_val)) if norm_fn is not bool else bool(_normalize_name(mrz_val))
            if not vis_present or not mrz_present:
                findings.append(
                    {
                        'rule_id': rule_id,
                        'rule_label': rule_label,
                        'validation_status': ValidationStatus.NEEDS_REVIEW,
                        'severity': ValidationSeverity.LOW,
                        'explanation': f'Cannot compare visual and MRZ {rel_field} because one source was not detected.',
                        'related_field': rel_field,
                        'evidence': {'visual': vis_val, 'mrz': mrz_val},
                    }
                )
            elif match_fn(vis_val, mrz_val):
                findings.append(
                    {
                        'rule_id': rule_id,
                        'rule_label': rule_label,
                        'validation_status': ValidationStatus.PASS,
                        'severity': ValidationSeverity.LOW,
                        'explanation': f'Visual and MRZ {rel_field} match consistently.',
                        'related_field': rel_field,
                        'evidence': {'visual': vis_val, 'mrz': mrz_val},
                    }
                )
            else:
                findings.append(
                    {
                        'rule_id': rule_id,
                        'rule_label': rule_label,
                        'validation_status': ValidationStatus.FAIL,
                        'severity': ValidationSeverity.HIGH,
                        'explanation': f'Inconsistency between visual {rel_field} ("{vis_val}") and MRZ {rel_field} ("{mrz_val}"); requires manual review.',
                        'related_field': rel_field,
                        'evidence': {'visual': vis_val, 'mrz': mrz_val},
                    }
                )

    # F. Extraction quality & classification review
    low_conf_fields = [
        f.field_name for f in fields_qs
        if f.extraction_status in (FieldExtractionStatus.REQUIRES_REVIEW, FieldExtractionStatus.UNREADABLE)
    ]
    needs_cls_review = ocr_result.classification_status == ClassificationStatus.NEEDS_REVIEW

    if low_conf_fields or needs_cls_review:
        reasons = []
        if low_conf_fields:
            reasons.append(f"low-confidence field(s): {', '.join(low_conf_fields)}")
        if needs_cls_review:
            reasons.append('uncertain document classification (NEEDS_REVIEW)')
        findings.append(
            {
                'rule_id': 'EXTRACTION_QUALITY',
                'rule_label': 'OCR Extraction & Classification Quality',
                'validation_status': ValidationStatus.NEEDS_REVIEW,
                'severity': ValidationSeverity.MEDIUM,
                'explanation': f"Manual review recommended due to {'; '.join(reasons)}.",
                'related_field': low_conf_fields[0] if low_conf_fields else '',
                'evidence': {
                    'average_confidence': float(ocr_result.average_confidence) if ocr_result.average_confidence is not None else None,
                    'low_confidence_fields': low_conf_fields,
                    'classification_status': ocr_result.classification_status,
                },
            }
        )
    else:
        findings.append(
            {
                'rule_id': 'EXTRACTION_QUALITY',
                'rule_label': 'OCR Extraction & Classification Quality',
                'validation_status': ValidationStatus.PASS,
                'severity': ValidationSeverity.LOW,
                'explanation': f'OCR confidence ({ocr_result.average_confidence}%) and document classification meet quality thresholds.',
                'related_field': '',
                'evidence': {
                    'average_confidence': float(ocr_result.average_confidence) if ocr_result.average_confidence is not None else None,
                },
            }
        )

    return _persist_findings(document, ocr_result, screening, user, version, findings, request, fields_by_name)


def _persist_findings(document, ocr_result, screening, user, version, findings, request=None, fields_by_name=None):
    with transaction.atomic():
        Document.objects.select_for_update().get(pk=document.pk)
        actual_last = (
            DocumentValidationResult.objects.filter(document=document).aggregate(max_v=Max('version')).get('max_v') or 0
        )
        version = actual_last + 1
        created = DocumentValidationResult.objects.bulk_create(
            [
                DocumentValidationResult(
                    document=document,
                    ocr_result=ocr_result,
                    screening=screening,
                    user=user,
                    version=version,
                    rule_id=item['rule_id'],
                    rule_label=item['rule_label'],
                    validation_status=item['validation_status'],
                    severity=item['severity'],
                    explanation=item['explanation'],
                    related_field=item.get('related_field', ''),
                    evidence=item.get('evidence', {}),
                )
                for item in findings
            ]
        )

        # Update ExtractedField validation statuses from matching findings
        if fields_by_name:
            status_priority = {
                ValidationStatus.FAIL: 4,
                ValidationStatus.NEEDS_REVIEW: 3,
                ValidationStatus.WARNING: 2,
                ValidationStatus.PASS: 1,
                ValidationStatus.NOT_APPLICABLE: 0,
            }
            field_updates = {}
            for item in findings:
                rf = item.get('related_field')
                if rf and rf in fields_by_name:
                    cur = field_updates.get(rf)
                    nxt = item['validation_status']
                    if cur is None or status_priority.get(nxt, 0) > status_priority.get(cur, 0):
                        field_updates[rf] = nxt

            for fname, vstatus in field_updates.items():
                field_obj = fields_by_name[fname]
                field_obj.validation_status = vstatus
                field_obj.save(update_fields=['validation_status', 'updated_at'])

        if screening is not None and screening.screening_status != ScreeningStatus.FAILED:
            screening.screening_status = ScreeningStatus.COMPLETED
            screening.save(update_fields=['screening_status', 'updated_at'])

    record_audit_event(
        AuditEventType.DOCUMENT_VALIDATED,
        user=user,
        request=request,
        entity_type='document',
        entity_id=str(document.id),
        metadata={
            'document_id': str(document.id),
            'version': version,
            'rules_evaluated': len(findings),
        },
    )
    return created
