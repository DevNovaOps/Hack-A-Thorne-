"""OCR & identity consistency risk scorer (provisional weight: 20%).

Prevents double-counting by reusing shared `validation:CROSS_FIELD_MRZ_*` dedup keys
when the document validation engine has already scored those same comparisons.
"""

from __future__ import annotations

from typing import Any

from apps.ocr.models import ClassificationStatus, FieldExtractionStatus, OCRJobStatus
from apps.validation.services.engine import REQUIRED_FIELDS_BY_TYPE

from .configuration import COMPONENT_WEIGHTS, SOURCE_ROUTES
from .evidence_collector import ScreeningEvidenceBundle


def score_ocr_risk(bundle: ScreeningEvidenceBundle, *, existing_dedup_keys: set[str] | None = None) -> dict[str, Any]:
    """Score OCR extraction quality, classification conflicts, and identity field consistency."""
    weight = COMPONENT_WEIGHTS['OCR']
    existing_keys = existing_dedup_keys or set()
    job = bundle.ocr_job
    ocr = bundle.ocr_result

    if job is None and ocr is None:
        return {
            'component': 'OCR',
            'label': 'OCR & Identity Consistency',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'NOT_RUN',
            'coverage_state': 'not_run',
            'source_record_ids': [],
            'findings': [],
            'explanation': 'OCR extraction has not been executed yet for this document.',
            'limitations': ['No OCR results persisted.'],
        }

    if job is not None and job.status == OCRJobStatus.FAILED and ocr is None:
        return {
            'component': 'OCR',
            'label': 'OCR & Identity Consistency',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'PROCESSING_FAILED',
            'coverage_state': 'failed',
            'source_record_ids': [str(job.id)],
            'findings': [],
            'explanation': 'OCR processing failed before producing extractable text or fields.',
            'limitations': [job.error_message or 'OCR job ended in FAILED state.'],
        }

    if ocr is None:
        return {
            'component': 'OCR',
            'label': 'OCR & Identity Consistency',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'NOT_AVAILABLE',
            'coverage_state': 'unavailable',
            'source_record_ids': [str(job.id)] if job else [],
            'findings': [],
            'explanation': 'OCR job exists but no OCRResult record is available yet.',
            'limitations': ['Awaiting OCR extraction completion.'],
        }

    raw_score = 0.0
    findings: list[dict[str, Any]] = []
    limitations: list[str] = []
    doc = bundle.screening.document
    fields_by_name = {f.field_name: f for f in bundle.ocr_fields}

    # 1. Document-type classification conflict (declared vs detected)
    declared_type = str(doc.document_type or 'OTHER').upper()
    detected_type = str(ocr.detected_document_type or 'OTHER').upper()
    if (
        declared_type != 'OTHER'
        and detected_type != 'OTHER'
        and ocr.classification_status == ClassificationStatus.CLASSIFIED
        and declared_type != detected_type
        and not (declared_type == 'NATIONAL_ID' and detected_type == 'AADHAAR')
    ):
        pts = 25.0
        raw_score += pts
        findings.append({
            'dedup_key': 'ocr:classification_conflict',
            'source_module': 'OCR',
            'source_record_id': str(ocr.id),
            'source_route': SOURCE_ROUTES['OCR'],
            'title': f'Document type conflict ({declared_type} vs {detected_type})',
            'severity': 'MEDIUM',
            'risk_contribution': pts,
            'explanation': (
                f'Uploaded document was declared as {declared_type}, but OCR classified it as '
                f'{detected_type} ({ocr.classification_confidence}% confidence).'
            ),
            'evidence_reference': f'OCRResult {ocr.id}',
            'review_recommendation': 'Confirm the correct document category before final screening.',
            'metadata': {'declared_type': declared_type, 'detected_type': detected_type},
        })
    elif ocr.classification_status == ClassificationStatus.NEEDS_REVIEW:
        limitations.append('Document type classification requires manual review (NEEDS_REVIEW).')

    # 2. Check missing mandatory fields ONLY if validation REQ_FIELDS_CHECK did not already penalize it
    eff_type = detected_type if detected_type != 'OTHER' else declared_type
    req_fields = REQUIRED_FIELDS_BY_TYPE.get(eff_type, REQUIRED_FIELDS_BY_TYPE.get('OTHER', ['full_name']))
    missing_req = [
        k for k in req_fields
        if not fields_by_name.get(k) or not (fields_by_name[k].extracted_value or '').strip()
    ]
    if missing_req and 'validation:REQ_FIELDS_CHECK' not in existing_keys:
        pts = min(25.0, 10.0 * len(missing_req))
        raw_score += pts
        findings.append({
            'dedup_key': 'ocr:missing_mandatory_fields',
            'source_module': 'OCR',
            'source_record_id': str(ocr.id),
            'source_route': SOURCE_ROUTES['OCR'],
            'title': 'Missing mandatory identity fields',
            'severity': 'MEDIUM' if len(missing_req) >= 2 else 'LOW',
            'risk_contribution': pts,
            'explanation': f"Mandatory field(s) not extracted for {eff_type}: {', '.join(missing_req)}.",
            'evidence_reference': f'OCRResult {ocr.id}',
            'review_recommendation': 'Inspect the original document image and verify missing fields.',
            'metadata': {'missing_fields': missing_req},
        })

    # 3. OCR extraction quality limitations (no heavy fraud penalty for low-res/blurry scan!)
    avg_conf = float(ocr.average_confidence) if ocr.average_confidence is not None else None
    low_conf_fields = [
        f.field_name for f in bundle.ocr_fields
        if f.extraction_status in (FieldExtractionStatus.REQUIRES_REVIEW, FieldExtractionStatus.UNREADABLE)
    ]
    if avg_conf is not None and avg_conf < 65.0:
        limitations.append(
            f'Average OCR confidence is low ({avg_conf:.1f}%); extraction quality may limit identity consistency checks.'
        )
        raw_score += 10.0
        findings.append({
            'dedup_key': 'ocr:low_extraction_quality',
            'source_module': 'OCR',
            'source_record_id': str(ocr.id),
            'source_route': SOURCE_ROUTES['OCR'],
            'title': 'Low OCR extraction quality',
            'severity': 'LOW',
            'risk_contribution': 10.0,
            'explanation': (
                f'Overall OCR confidence is {avg_conf:.1f}%. Low text clarity is an evidence limitation, '
                'not proof of fraud.'
            ),
            'evidence_reference': f'OCRResult {ocr.id}',
            'review_recommendation': 'Verify extracted values visually against the original scan.',
            'metadata': {'average_confidence': avg_conf},
        })
    elif low_conf_fields:
        limitations.append(
            f"Field(s) flagged for manual review or unreadable: {', '.join(low_conf_fields)}."
        )

    # 4. Report MRZ disagreement ONLY if validation did NOT already record that exact field check
    mrz = ocr.mrz_data if isinstance(ocr.mrz_data, dict) else {}
    if mrz.get('detected') and mrz.get('malformed') and 'validation:MRZ_STRUCTURE_CHECK' not in existing_keys:
        pts = 25.0
        raw_score += pts
        findings.append({
            'dedup_key': 'validation:MRZ_STRUCTURE_CHECK',
            'source_module': 'OCR',
            'source_record_id': str(ocr.id),
            'source_route': SOURCE_ROUTES['OCR'],
            'title': 'Malformed MRZ detected by OCR',
            'severity': 'HIGH',
            'risk_contribution': pts,
            'explanation': 'OCR detected an MRZ block with malformed structure or incomplete lines.',
            'evidence_reference': f'OCRResult {ocr.id}',
            'review_recommendation': 'Inspect MRZ zone manually on the original document.',
            'metadata': {'mrz_format': mrz.get('format')},
        })

    # Optional fields missing carry 0 penalty by design
    score = round(min(100.0, raw_score), 2)
    explanation = (
        f'Evaluated {len(bundle.ocr_fields)} extracted field(s) for {eff_type}'
        + (f' (avg OCR confidence {avg_conf:.1f}%).' if avg_conf is not None else '.')
    )
    if not findings:
        explanation += ' No OCR classification conflicts or identity-field risk signals detected.'

    return {
        'component': 'OCR',
        'label': 'OCR & Identity Consistency',
        'weight': weight,
        'score': score,
        'eligible': True,
        'evidence_status': 'COMPLETED',
        'coverage_state': 'partial' if (avg_conf is not None and avg_conf < 65.0) or ocr.classification_status == ClassificationStatus.NEEDS_REVIEW else 'completed',
        'source_record_ids': [str(ocr.id)],
        'findings': findings,
        'explanation': explanation,
        'limitations': limitations,
    }
