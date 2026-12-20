"""Document validation risk scorer (provisional weight: 25%)."""

from __future__ import annotations

from typing import Any

from apps.validation.models import ValidationStatus

from .configuration import COMPONENT_WEIGHTS, SOURCE_ROUTES
from .evidence_collector import ScreeningEvidenceBundle


def score_validation_risk(bundle: ScreeningEvidenceBundle) -> dict[str, Any]:
    """Derive deterministic validation risk from persisted DocumentValidationResult records."""
    weight = COMPONENT_WEIGHTS['VALIDATION']
    results = bundle.validation_results

    if not results:
        return {
            'component': 'VALIDATION',
            'label': 'Document Validation',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'NOT_RUN',
            'coverage_state': 'not_run',
            'source_record_ids': [],
            'findings': [],
            'explanation': 'Document validation has not been executed yet. Missing validation evidence is not treated as clean or high risk.',
            'limitations': ['No validation rules persisted for this screening document.'],
        }

    # Check OCR prerequisite rule only
    if len(results) == 1 and results[0].rule_id == 'OCR_PREREQUISITE':
        return {
            'component': 'VALIDATION',
            'label': 'Document Validation',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'INSUFFICIENT_EVIDENCE',
            'coverage_state': 'unavailable',
            'source_record_ids': [str(results[0].id)],
            'findings': [],
            'explanation': 'Validation could not evaluate rules because OCR extraction has not been completed.',
            'limitations': ['OCR prerequisite missing for document validation.'],
        }

    raw_score = 0.0
    findings: list[dict[str, Any]] = []
    limitations: list[str] = []
    passed_count = 0
    review_count = 0
    fail_count = 0
    source_ids = [str(r.id) for r in results]

    for r in results:
        status = r.validation_status
        rule_id = r.rule_id
        if status == ValidationStatus.PASS:
            passed_count += 1
            continue
        if status == ValidationStatus.NOT_APPLICABLE:
            continue

        if status == ValidationStatus.FAIL:
            fail_count += 1
            if rule_id == 'DATE_EXPIRY_CHECK':
                pts, sev, title, rec = (
                    35.0,
                    'HIGH',
                    'Document has expired',
                    'Verify travel eligibility and secondary identification before proceeding.',
                )
            elif rule_id == 'DATE_CHRONOLOGY_CHECK':
                pts, sev, title, rec = (
                    35.0,
                    'HIGH',
                    'Invalid date chronology detected',
                    'Inspect issue, birth, and expiry dates against original document.',
                )
            elif rule_id == 'MRZ_STRUCTURE_CHECK':
                pts, sev, title, rec = (
                    30.0,
                    'HIGH',
                    'MRZ structure or check-digit failure',
                    'Inspect MRZ lines manually; check for OCR misreads or altered digits.',
                )
            elif rule_id == 'DOC_NUMBER_FORMAT':
                pts, sev, title, rec = (
                    20.0,
                    'MEDIUM',
                    'Document number format invalid',
                    'Verify document number syntax against issuing authority template.',
                )
            elif rule_id.startswith('CROSS_FIELD_MRZ_'):
                field_label = rule_id.replace('CROSS_FIELD_MRZ_', '').replace('_', ' ').title()
                pts, sev, title, rec = (
                    25.0,
                    'HIGH',
                    f'Visual vs MRZ mismatch ({field_label})',
                    f'Compare visual {field_label.lower()} directly against MRZ text.',
                )
            elif rule_id == 'REQ_FIELDS_CHECK':
                pts, sev, title, rec = (
                    20.0,
                    'MEDIUM',
                    'Multiple mandatory fields missing',
                    'Review original document image and re-run OCR if obscured.',
                )
            else:
                pts, sev, title, rec = (
                    15.0,
                    'MEDIUM',
                    r.rule_label or rule_id,
                    'Inspect validation rule finding manually.',
                )
            findings.append({
                'dedup_key': f'validation:{rule_id}',
                'source_module': 'VALIDATION',
                'source_record_id': str(r.id),
                'source_route': SOURCE_ROUTES['VALIDATION'],
                'title': title,
                'severity': sev,
                'risk_contribution': pts,
                'explanation': r.explanation,
                'evidence_reference': f'Rule {rule_id} (v{r.version})',
                'review_recommendation': rec,
                'metadata': {'rule_id': rule_id, 'validation_status': status},
            })
            raw_score += pts
        elif status in (ValidationStatus.NEEDS_REVIEW, ValidationStatus.WARNING):
            review_count += 1
            if rule_id == 'EXTRACTION_QUALITY':
                limitations.append(r.explanation)
                continue
            if rule_id == 'MRZ_STRUCTURE_CHECK':
                limitations.append(r.explanation)
                findings.append({
                    'dedup_key': f'validation:{rule_id}',
                    'source_module': 'VALIDATION',
                    'source_record_id': str(r.id),
                    'source_route': SOURCE_ROUTES['VALIDATION'],
                    'title': 'MRZ unavailable or requires review',
                    'severity': 'MEDIUM',
                    'risk_contribution': 10.0,
                    'explanation': r.explanation,
                    'evidence_reference': f'Rule {rule_id} (v{r.version})',
                    'review_recommendation': 'Inspect MRZ zone visually on the original document.',
                    'metadata': {'rule_id': rule_id, 'validation_status': status},
                })
                raw_score += 10.0
            elif rule_id == 'REQ_FIELDS_CHECK':
                limitations.append(r.explanation)
                raw_score += 8.0
                findings.append({
                    'dedup_key': f'validation:{rule_id}',
                    'source_module': 'VALIDATION',
                    'source_record_id': str(r.id),
                    'source_route': SOURCE_ROUTES['VALIDATION'],
                    'title': 'Mandatory field requires review',
                    'severity': 'LOW',
                    'risk_contribution': 8.0,
                    'explanation': r.explanation,
                    'evidence_reference': f'Rule {rule_id} (v{r.version})',
                    'review_recommendation': 'Confirm missing required field on the source document.',
                    'metadata': {'rule_id': rule_id, 'validation_status': status},
                })
            else:
                ev = r.evidence if isinstance(r.evidence, dict) else {}
                if ev.get('comparison_outcome') == 'INSUFFICIENT_EVIDENCE':
                    limitations.append(r.explanation)
                else:
                    limitations.append(r.explanation)
                    raw_score += 5.0
                    findings.append({
                        'dedup_key': f'validation:{rule_id}',
                        'source_module': 'VALIDATION',
                        'source_record_id': str(r.id),
                        'source_route': SOURCE_ROUTES['VALIDATION'],
                        'title': f'{r.rule_label} needs review',
                        'severity': 'LOW',
                        'risk_contribution': 5.0,
                        'explanation': r.explanation,
                        'evidence_reference': f'Rule {rule_id} (v{r.version})',
                        'review_recommendation': 'Verify field manually against the original scan.',
                        'metadata': {'rule_id': rule_id, 'validation_status': status},
                    })

    # Record OCR noise normalization pass notes transparently as INFO limitation (0 penalty)
    for r in results:
        if r.rule_id == 'CROSS_FIELD_MRZ_NATIONALITY' and r.validation_status == ValidationStatus.PASS:
            ev = r.evidence if isinstance(r.evidence, dict) else {}
            if ev.get('ocr_noise_warning'):
                limitations.append(r.explanation)

    score = round(min(100.0, raw_score), 2)
    explanation = (
        f'{passed_count} rule(s) passed, {fail_count} failed, and {review_count} flagged for review '
        f'(validation v{bundle.validation_version}).'
    )
    if fail_count == 0 and review_count == 0:
        explanation += ' All evaluated validation rules passed with no positive risk contribution.'

    return {
        'component': 'VALIDATION',
        'label': 'Document Validation',
        'weight': weight,
        'score': score,
        'eligible': True,
        'evidence_status': 'COMPLETED',
        'coverage_state': 'completed',
        'source_record_ids': source_ids,
        'findings': findings,
        'explanation': explanation,
        'limitations': limitations,
    }
