"""Single-source-of-truth Screening Report builder aggregating persisted Phase 1–7 evidence.

Used identically by:
  - On-screen React Screening Report API
  - Server-side ReportLab PDF generator
  - Structured JSON export endpoint

Strict privacy & anti-overclaim rules:
  - Sensitive identity numbers are masked (`mask_identifier` / `mask_mrz_line`).
  - Zero raw facial embeddings or private filesystem paths ever appear in output.
  - Every module status is derived strictly from real database records — never hardcoded.
  - Officer decisions remain distinct from AI-generated findings and risk scores.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from django.db.models import Max, Q
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.face_verification.models import FaceVerification, FaceVerificationStatus, LivenessStatus
from apps.face_verification.presentation import build_presentation
from apps.forensics.models import AIForensicAnalysis, AIForensicAssessment, AIForensicStatus, ForensicAnalysis, ForensicAnalysisStatus
from apps.ocr.models import ExtractedField, OCRJob, OCRJobStatus, OCRResult
from apps.risk_assessment.models import RiskAssessment
from apps.risk_assessment.services.configuration import RISK_DISCLAIMER, SCORING_VERSION, WEIGHTING_LIMITATION
from apps.screenings.models import Screening
from apps.validation.models import DocumentValidationResult, ValidationStatus
from apps.watchlist.models import WatchlistMatch

from .masking import mask_identifier, safe_filename_token, sanitize_ocr_field_value

REPORT_SCHEMA_VERSION = 'verishield-report-1.1'

FORENSIC_DISCLAIMER = (
    'Anomalies detected by forensic analysis are indicators requiring further investigation '
    'and do not independently establish document forgery.'
)

STANDARD_LIMITATIONS = [
    'AI-assisted screening results are decision-support aids, not final legal or immigration determinations.',
    FORENSIC_DISCLAIMER,
    'Biometric cosine similarity is a mathematical embedding similarity metric, NOT a percentage probability of identity.',
    'Static uploaded images cannot establish genuine physical presence (liveness remains NOT VERIFIED).',
    'Missing, unrun, failed, or degraded evidence must be reviewed explicitly and is never treated as zero risk.',
    'Final screening approval, escalation, or rejection authority remains strictly with authorized human officers.',
]


def _iso(dt) -> str | None:
    return dt.isoformat() if dt else None


def _compute_validation_summary(results: list[DocumentValidationResult]) -> dict[str, Any]:
    counts = {'passed': 0, 'failed': 0, 'warnings': 0, 'needs_review': 0, 'not_applicable': 0}
    rules_out = []
    for r in results:
        if r.validation_status == ValidationStatus.PASS:
            counts['passed'] += 1
        elif r.validation_status == ValidationStatus.FAIL:
            counts['failed'] += 1
        elif r.validation_status == ValidationStatus.WARNING:
            counts['warnings'] += 1
        elif r.validation_status == ValidationStatus.NEEDS_REVIEW:
            counts['needs_review'] += 1
        else:
            counts['not_applicable'] += 1
        rules_out.append({
            'id': str(r.id),
            'rule_id': r.rule_id,
            'rule_label': r.rule_label,
            'validation_status': r.validation_status,
            'severity': r.severity,
            'explanation': r.explanation,
            'related_field': r.related_field,
        })
    return {
        'total_rules': len(results),
        **counts,
        'rules': rules_out,
    }


def build_screening_report(
    screening: Screening,
    *,
    report_id: str | None = None,
    report_version: int | None = None,
    risk_assessment_override: RiskAssessment | None = None,
) -> dict[str, Any]:
    """Assemble the complete, masked, persisted Screening Report dict for a screening case."""
    doc: Document = screening.document
    owner = screening.user
    generated_at = timezone.now()

    # Optimized queries (zero N+1)
    ocr_job = (
        OCRJob.objects.filter(document=doc, user=owner)
        .order_by('-version', '-created_at')
        .first()
    )
    ocr_result = (
        OCRResult.objects.filter(document=doc, job__user=owner)
        .select_related('job')
        .order_by('-created_at')
        .first()
    )
    ocr_fields = (
        list(ExtractedField.objects.filter(ocr_result=ocr_result).order_by('source_page', 'field_name'))
        if ocr_result is not None
        else []
    )
    fields_by_name = {f.field_name: f for f in ocr_fields}

    val_qs = DocumentValidationResult.objects.filter(document=doc, user=owner)
    max_val_ver = val_qs.aggregate(m=Max('version')).get('m')
    val_results = (
        list(val_qs.filter(version=max_val_ver).order_by('created_at'))
        if max_val_ver
        else []
    )
    val_summary = _compute_validation_summary(val_results)

    forensic_analysis = (
        ForensicAnalysis.objects.filter(document=doc, user=owner)
        .prefetch_related('findings')
        .order_by('-version', '-created_at')
        .first()
    )
    forensic_findings = list(forensic_analysis.findings.all()) if forensic_analysis else []
    ai_forensic = (
        AIForensicAnalysis.objects.filter(document=doc, user=owner)
        .order_by('-created_at')
        .first()
    )

    face_ver = (
        FaceVerification.objects.filter(screening=screening, user=owner)
        .select_related('reviewed_by')
        .order_by('-version', '-created_at')
        .first()
    )
    face_pres = build_presentation(face_ver) if face_ver is not None else None

    if risk_assessment_override is not None:
        risk = (
            RiskAssessment.objects.select_related('reviewed_by', 'screening')
            .prefetch_related('findings')
            .get(pk=risk_assessment_override.pk)
        )
        latest_risk_ver = (
            RiskAssessment.objects.filter(screening=screening).aggregate(m=Max('version')).get('m')
        )
        is_latest_assessment = (risk.version == latest_risk_ver)
    else:
        risk = (
            RiskAssessment.objects.filter(screening=screening, user=owner)
            .select_related('reviewed_by', 'screening')
            .prefetch_related('findings')
            .order_by('-version', '-created_at')
            .first()
        )
        is_latest_assessment = True

    risk_findings = list(risk.findings.all()) if risk else []

    # Pull relevant audit trail (never expose IP/user agent unnecessarily in exported JSON? Keep minimal safe audit fields)
    entity_ids = [str(screening.id), str(doc.id)]
    if ocr_job:
        entity_ids.append(str(ocr_job.id))
    if forensic_analysis:
        entity_ids.append(str(forensic_analysis.id))
    if ai_forensic:
        entity_ids.append(str(ai_forensic.id))
    if face_ver:
        entity_ids.append(str(face_ver.id))
    if risk:
        entity_ids.append(str(risk.id))

    audit_qs = (
        AuditLog.objects.filter(
            Q(entity_id__in=entity_ids) | Q(metadata__screening_id=str(screening.id))
        )
        .select_related('user')
        .order_by('-created_at')[:40]
    )
    audit_events = [
        {
            'id': str(ev.id),
            'event_type': ev.event_type,
            'entity_type': ev.entity_type,
            'actor': ev.user.full_name if ev.user else 'System',
            'actor_email': ev.user.email if ev.user else '',
            'timestamp': _iso(ev.created_at),
            'summary_meta': {
                k: v for k, v in (ev.metadata or {}).items()
                if k not in {'ip', 'password', 'token', 'embedding'}
            },
        }
        for ev in audit_qs
    ]

    # --- Explicit 8-stage pipeline statuses (strictly from real records!) ---
    upload_status = 'COMPLETED'
    preview_status = 'COMPLETED'

    if ocr_job is None and ocr_result is None:
        ocr_status = 'NOT_STARTED'
        ocr_metric = 'OCR extraction not started'
    elif ocr_job and ocr_job.status == OCRJobStatus.FAILED and ocr_result is None:
        ocr_status = 'FAILED'
        ocr_metric = 'OCR extraction failed'
    elif ocr_result is None:
        ocr_status = 'PENDING'
        ocr_metric = 'OCR job queued/processing'
    else:
        extracted_cnt = sum(1 for f in ocr_fields if (f.extracted_value or '').strip())
        avg_c = float(ocr_result.average_confidence) if ocr_result.average_confidence is not None else None
        ocr_status = 'COMPLETED' if extracted_cnt > 0 else 'INSUFFICIENT_EVIDENCE'
        ocr_metric = f'{extracted_cnt}/{len(ocr_fields)} fields extracted' + (f' · {avg_c:.1f}% OCR conf' if avg_c is not None else '')

    if not val_results:
        val_status = 'NOT_STARTED'
        val_metric = 'Validation not started'
    elif len(val_results) == 1 and val_results[0].rule_id == 'OCR_PREREQUISITE':
        val_status = 'INSUFFICIENT_EVIDENCE'
        val_metric = 'Awaiting OCR prerequisite'
    else:
        val_status = 'COMPLETED' if val_summary['failed'] == 0 and val_summary['needs_review'] == 0 else 'PARTIALLY_COMPLETED'
        val_metric = f"{val_summary['passed']}/{val_summary['total_rules']} passed · {val_summary['failed']} failed"

    trad_ready = forensic_analysis is not None and forensic_analysis.status not in (
        ForensicAnalysisStatus.PENDING,
        ForensicAnalysisStatus.PROCESSING,
        ForensicAnalysisStatus.ANALYSIS_FAILED,
    )
    ai_ready = ai_forensic is not None and ai_forensic.status == AIForensicStatus.COMPLETED
    ai_signal_count = 0
    if forensic_analysis is None and ai_forensic is None:
        for_status = 'NOT_STARTED'
        for_metric = 'Forensic analysis not started'
    elif not trad_ready and not ai_ready:
        for_failed = (forensic_analysis and forensic_analysis.status == ForensicAnalysisStatus.ANALYSIS_FAILED) or (
            ai_forensic and ai_forensic.status == AIForensicStatus.ANALYSIS_FAILED
        )
        for_status = 'FAILED' if for_failed else 'INSUFFICIENT_EVIDENCE'
        for_metric = 'Forensic processing failed' if for_failed else 'Forensic evidence unavailable'
    else:
        trad_count = len(forensic_findings)
        anom_cnt = sum(1 for f in forensic_findings if f.status == 'POTENTIAL_ANOMALY')
        for_status = 'COMPLETED' if (trad_ready and ai_ready) else 'PARTIALLY_COMPLETED'
        metric_parts: list[str] = []
        if trad_ready:
            check_word = 'check' if trad_count == 1 else 'checks'
            ind_word = 'indicator' if anom_cnt == 1 else 'indicators'
            metric_parts.append(f'{trad_count} traditional forensic {check_word}')
            metric_parts.append(f'{anom_cnt} traditional anomaly {ind_word}')
        if ai_ready and ai_forensic is not None:
            if ai_forensic.assessment == AIForensicAssessment.POTENTIAL_ANOMALY:
                ai_signal_count = 1
                metric_parts.append('1 uncalibrated AI localization signal')
            elif ai_forensic.assessment == AIForensicAssessment.NEEDS_REVIEW:
                ai_signal_count = 1
                metric_parts.append('1 uncalibrated AI review signal')
            else:
                ai_signal_count = 0
                metric_parts.append('0 uncalibrated AI localization signals')
        else:
            ai_signal_count = 0
        for_metric = ' · '.join(metric_parts) if metric_parts else 'Forensic evidence recorded'

    if face_ver is None:
        bio_status = 'NOT_STARTED'
        bio_metric = 'Face verification not started'
    elif face_ver.verification_status == FaceVerificationStatus.PROCESSING_FAILED:
        bio_status = 'FAILED'
        bio_metric = 'Face verification failed'
    elif face_ver.similarity_score is None:
        bio_status = 'INSUFFICIENT_EVIDENCE'
        bio_metric = 'No usable face detected'
    else:
        sim_v = float(face_ver.similarity_score)
        liveness_incomplete = face_ver.liveness_status in (LivenessStatus.LIVENESS_NOT_VERIFIED, LivenessStatus.LIVENESS_UNAVAILABLE)
        bio_status = 'PARTIALLY_COMPLETED' if liveness_incomplete else 'COMPLETED'
        bio_metric = f"cosine {sim_v:.4f} · {face_pres['similarity_interpretation']}"

    if risk is None:
        risk_stage_status = 'NOT_STARTED'
        risk_metric = 'Risk assessment not calculated'
    elif risk.assessment_status == 'INSUFFICIENT_EVIDENCE':
        risk_stage_status = 'INSUFFICIENT_EVIDENCE'
        risk_metric = 'Insufficient evidence for composite score'
    elif risk.assessment_status == 'PARTIAL_ASSESSMENT':
        risk_stage_status = 'PARTIALLY_COMPLETED'
        risk_metric = f'{float(risk.risk_index):.1f}/100 ({risk.risk_classification}) · {float(risk.evidence_coverage):.1f}% cov'
    else:
        risk_stage_status = 'COMPLETED'
        risk_metric = f'{float(risk.risk_index):.1f}/100 ({risk.risk_classification})'

    pipeline = [
        {'stage': 1, 'key': 'upload', 'label': 'Document Upload', 'status': upload_status, 'timestamp': _iso(doc.created_at), 'output': f'{doc.mime_type} · {doc.file_size} bytes', 'findings_count': 0, 'route': '/screening/new'},
        {'stage': 2, 'key': 'preview', 'label': 'Document Preview', 'status': preview_status, 'timestamp': _iso(doc.created_at), 'output': 'Private document staged', 'findings_count': 0, 'route': '/screening/preview'},
        {'stage': 3, 'key': 'ocr', 'label': 'OCR Extraction', 'status': ocr_status, 'timestamp': _iso(ocr_result.created_at if ocr_result else (ocr_job.completed_at if ocr_job else None)), 'output': ocr_metric, 'findings_count': sum(1 for f in ocr_fields if f.extraction_status in ('REQUIRES_REVIEW', 'UNREADABLE')), 'route': '/screening/ocr'},
        {'stage': 4, 'key': 'validation', 'label': 'Document Validation', 'status': val_status, 'timestamp': _iso(val_results[0].created_at if val_results else None), 'output': val_metric, 'findings_count': val_summary['failed'] + val_summary['needs_review'], 'route': '/screening/validation'},
        {'stage': 5, 'key': 'forensics', 'label': 'Forensic Tampering Analysis', 'status': for_status, 'timestamp': _iso(forensic_analysis.completed_at if forensic_analysis else (ai_forensic.created_at if ai_forensic else None)), 'output': for_metric, 'findings_count': sum(1 for f in forensic_findings if f.status in ('POTENTIAL_ANOMALY', 'NEEDS_REVIEW')) + ai_signal_count, 'route': '/screening/tampering'},
        {'stage': 6, 'key': 'biometrics', 'label': 'Face Verification', 'status': bio_status, 'timestamp': _iso(face_ver.created_at if face_ver else None), 'output': bio_metric, 'findings_count': 1 if (face_ver and face_ver.manual_review_required) else 0, 'route': '/screening/face-verification'},
        {'stage': 7, 'key': 'risk', 'label': 'AI Risk Assessment', 'status': risk_stage_status, 'timestamp': _iso(risk.created_at if risk else None), 'output': risk_metric, 'findings_count': len(risk_findings), 'route': '/screening/risk-assessment'},
        {'stage': 8, 'key': 'report', 'label': 'Screening Report', 'status': 'COMPLETED', 'timestamp': _iso(generated_at), 'output': 'Aggregated from persisted records', 'findings_count': 0, 'route': '/screening/report'},
    ]

    # Severity summary across risk findings (or raw counts if risk not calculated)
    sev_counts = {'CRITICAL': 0, 'HIGH': 0, 'MEDIUM': 0, 'LOW': 0, 'INFO': 0}
    if risk is not None:
        for f in risk_findings:
            if f.severity in sev_counts:
                sev_counts[f.severity] += 1
    else:
        for r in val_results:
            if r.validation_status == ValidationStatus.FAIL and r.severity in sev_counts:
                sev_counts[r.severity] += 1
        for f in forensic_findings:
            if f.status == 'POTENTIAL_ANOMALY' and f.severity in sev_counts:
                sev_counts[f.severity] += 1

    # Subject & Document summary (masked!)
    doc_num_raw = (
        doc.document_number
        or (fields_by_name['document_number'].extracted_value if 'document_number' in fields_by_name else '')
        or (fields_by_name['passport_number'].extracted_value if 'passport_number' in fields_by_name else '')
        or ''
    )
    issuing_country = (
        fields_by_name['issuing_country'].extracted_value
        if 'issuing_country' in fields_by_name
        else ''
    )
    expiry_date = (
        fields_by_name['expiry_date'].extracted_value
        if 'expiry_date' in fields_by_name
        else ''
    )
    effective_doc_type = (
        ocr_result.document_subtype or ocr_result.detected_document_type
        if ocr_result and ocr_result.detected_document_type not in ('', 'OTHER')
        else doc.document_type
    )

    overall_status = (
        risk.assessment_status
        if risk is not None
        else ('PARTIALLY_COMPLETED' if any(s['status'] in ('COMPLETED', 'PARTIALLY_COMPLETED') for s in pipeline[2:7]) else 'NOT_STARTED')
    )

    # Safe OCR field serialization with masking
    ocr_section = {
        'available': ocr_result is not None,
        'status': ocr_status,
        'engine_name': ocr_job.engine_name if ocr_job else None,
        'engine_version': ocr_job.engine_version if ocr_job else None,
        'detected_language': ocr_result.detected_language_name if ocr_result else None,
        'detected_languages': ocr_result.detected_languages if ocr_result else [],
        'detected_script': ocr_result.detected_script if ocr_result else None,
        'average_confidence': float(ocr_result.average_confidence) if (ocr_result and ocr_result.average_confidence is not None) else None,
        'classification_status': ocr_result.classification_status if ocr_result else None,
        'classification_confidence': float(ocr_result.classification_confidence) if (ocr_result and ocr_result.classification_confidence is not None) else None,
        'fields': [
            {
                'field_name': f.field_name,
                'field_label': f.field_label,
                'value': sanitize_ocr_field_value(f.field_name, f.extracted_value),
                'normalized_value': sanitize_ocr_field_value(f.field_name, f.normalized_value),
                'confidence': float(f.confidence) if f.confidence is not None else None,
                'extraction_status': f.extraction_status,
                'validation_status': f.validation_status,
                'source_page': f.source_page,
            }
            for f in ocr_fields
        ],
        'missing_fields': [
            f.field_label for f in ocr_fields
            if f.extraction_status == 'NOT_DETECTED' or not (f.extracted_value or '').strip()
        ],
    }

    forensics_section = {
        'available': bool(trad_ready or ai_ready),
        'status': for_status,
        'engine_version': forensic_analysis.engine_version if forensic_analysis else None,
        'analysis_id': str(forensic_analysis.id) if forensic_analysis else None,
        'analysis_status': forensic_analysis.status if forensic_analysis else None,
        'analyzed_page': (forensic_analysis.summary or {}).get('analyzed_page') if forensic_analysis else None,
        'physical_damage': (forensic_analysis.summary or {}).get('physical_damage') if forensic_analysis else None,
        'disclaimer': FORENSIC_DISCLAIMER,
        'evidence_keys': list((forensic_analysis.evidence_paths or {}).keys()) if forensic_analysis else [],
        'techniques': [
            {
                'detection_type': f.detection_type,
                'title': f.title,
                'status': f.status,
                'severity': f.severity,
                'description': f.description,
                'evidence_reference': f.evidence_reference,
                'confidence': float(f.confidence) if f.confidence is not None else None,
            }
            for f in forensic_findings
        ],
        'ai_forensic': (
            {
                'id': str(ai_forensic.id),
                'model_name': ai_forensic.model_name,
                'model_version': ai_forensic.model_version,
                'device': ai_forensic.device,
                'status': ai_forensic.status,
                'assessment': ai_forensic.assessment,
                'page_num': ai_forensic.page_num,
                'raw_score_note': (
                    'Raw deep-learning localization signal is uncalibrated and NOT a fraud probability.'
                ),
            }
            if ai_forensic is not None
            else None
        ),
    }

    biometric_section = (
        {
            'available': True,
            'status': bio_status,
            'verification_id': str(face_ver.id),
            'model_name': face_ver.model_name,
            'model_version': face_ver.model_version,
            'detector_model': face_ver.detector_model,
            'document_face_detected': bool((face_ver.document_face or {}).get('detected')),
            'document_face_count': int((face_ver.document_face or {}).get('face_count') or 0),
            'selfie_face_detected': bool((face_ver.selfie_face or {}).get('detected')),
            'selfie_face_count': int((face_ver.selfie_face or {}).get('face_count') or 0),
            'similarity_score': float(face_ver.similarity_score) if face_ver.similarity_score is not None else None,
            'calibration_status': face_pres['calibration_status'],
            'match_threshold': face_pres['match_threshold'],
            'similarity_interpretation': face_pres['similarity_interpretation'],
            'document_quality_label': face_pres['document_quality_label'],
            'selfie_quality_label': face_pres['selfie_quality_label'],
            'liveness_status': face_ver.liveness_status,
            'liveness_display_status': face_pres['liveness_display_status'],
            'liveness_explanation': face_pres['liveness_display_explanation'],
            'probability_disclaimer': face_pres['probability_disclaimer'],
            'officer_decision': face_ver.officer_review_decision,
            'officer_decision_label': face_pres['decision_label'],
            'officer_notes': face_ver.officer_review_notes,
            'reviewed_by_name': face_ver.reviewed_by.full_name if face_ver.reviewed_by_id and face_ver.reviewed_by else None,
            'reviewed_at': _iso(face_ver.reviewed_at),
        }
        if face_ver is not None and face_pres is not None
        else {
            'available': False,
            'status': 'NOT_STARTED',
            'probability_disclaimer': 'Biometric verification has not been executed for this screening case.',
        }
    )

    evidence_summary = (risk.evidence_summary or {}) if risk is not None else {}
    bio_comp_item = next(
        (c for c in ((risk.component_breakdown or []) if risk is not None else []) if c.get('component') == 'BIOMETRICS'),
        {},
    )
    risk_is_outdated = bool(risk is not None and risk.scoring_version != SCORING_VERSION)

    # Latest underlying evidence timestamp for stale-report detection
    source_timestamps = [
        ocr_result.created_at if ocr_result else None,
        val_results[0].created_at if val_results else None,
        (forensic_analysis.completed_at or forensic_analysis.created_at) if forensic_analysis else None,
        ai_forensic.created_at if ai_forensic else None,
        (face_ver.updated_at or face_ver.created_at) if face_ver else None,
        risk.updated_at if risk else None,
    ]
    latest_source_ts = max((t for t in source_timestamps if t is not None), default=None)

    stale_reasons: list[str] = []
    module_updated_after_risk = False
    if risk is not None and risk_is_outdated:
        stale_reasons.append(
            f'Risk assessment uses previous scoring methodology ({risk.scoring_version}); '
            f'current methodology is {SCORING_VERSION}. Recalculate risk assessment.'
        )
    if risk is not None and latest_source_ts is not None:
        module_timestamps = [t for t in source_timestamps[:-1] if t is not None]
        if module_timestamps and max(module_timestamps) > risk.created_at:
            module_updated_after_risk = True
            stale_reasons.append(
                'One or more screening modules were updated after the latest risk assessment. '
                'Recalculate risk assessment before issuing a final report.'
            )
    if not is_latest_assessment:
        stale_reasons.append('This view reflects a historical risk assessment version, not the latest version.')

    # Honest trigger handling for legacy v1.0 rows (never contradict FORENSIC REVIEW REQUIRED with "None")
    raw_triggers = list(evidence_summary.get('recommendation_triggers') or [])
    if risk is not None and not raw_triggers and risk.recommendation and risk.recommendation != 'STANDARD REVIEW':
        raw_triggers = [
            f"Legacy assessment ({risk.scoring_version}) predates persisted trigger logging; "
            f"recommendation '{risk.recommendation}' must be verified by recalculating under {SCORING_VERSION}."
        ]

    # Distinct status dimensions — a successfully generated PDF NEVER implies all checks completed!
    report_generation_status = 'GENERATED'
    screening_assessment_status = overall_status
    if risk is None:
        risk_calculation_status = 'NOT_CALCULATED'
    elif risk_is_outdated:
        risk_calculation_status = 'STALE_OUTDATED_METHODOLOGY'
    elif module_updated_after_risk:
        risk_calculation_status = 'STALE_EVIDENCE_UPDATED'
    elif risk.assessment_status == 'INSUFFICIENT_EVIDENCE':
        risk_calculation_status = 'INSUFFICIENT_EVIDENCE'
    else:
        risk_calculation_status = 'CALCULATED'

    risk_section = (
        {
            'available': True,
            'id': str(risk.id),
            'version': risk.version,
            'is_latest': is_latest_assessment,
            'is_outdated_methodology': risk_is_outdated,
            'current_scoring_version': SCORING_VERSION,
            'risk_index': float(risk.risk_index) if risk.risk_index is not None else None,
            'risk_classification': risk.risk_classification,
            'assessment_status': risk.assessment_status,
            'evidence_coverage': float(risk.evidence_coverage),
            'coverage_numerator': evidence_summary.get('coverage_numerator'),
            'coverage_denominator': evidence_summary.get('coverage_denominator'),
            'coverage_why_partial': evidence_summary.get('coverage_why_partial', []),
            'is_renormalized': bool(evidence_summary.get('is_renormalized', False)),
            'scoring_version': risk.scoring_version,
            'explanation': risk.explanation,
            'recommendation': risk.recommendation,
            'recommendation_explanation': risk.recommendation_explanation,
            'recommendation_triggers': raw_triggers,
            'formula': evidence_summary.get('formula', ''),
            'coverage_definition': evidence_summary.get('coverage_definition', ''),
            'weighting_limitation': evidence_summary.get('weighting_limitation', WEIGHTING_LIMITATION),
            'disclaimer': risk.disclaimer or RISK_DISCLAIMER,
            'component_breakdown': risk.component_breakdown,
            'findings': [
                {
                    'id': str(f.id),
                    'source_module': f.source_module,
                    'source_route': f.source_route,
                    'title': f.title,
                    'severity': f.severity,
                    'risk_contribution': float(f.risk_contribution),
                    'explanation': f.explanation,
                    'evidence_reference': f.evidence_reference,
                    'review_recommendation': f.review_recommendation,
                }
                for f in risk_findings
            ],
            'officer_decision': risk.officer_review_decision,
            'officer_notes': risk.officer_review_notes,
            'reviewed_by_name': risk.reviewed_by.full_name if risk.reviewed_by_id and risk.reviewed_by else None,
            'reviewed_by_email': risk.reviewed_by.email if risk.reviewed_by_id and risk.reviewed_by else None,
            'reviewed_at': _iso(risk.reviewed_at),
            'created_at': _iso(risk.created_at),
        }
        if risk is not None
        else {
            'available': False,
            'status': 'NOT_STARTED',
            'risk_index': None,
            'risk_classification': 'INSUFFICIENT_EVIDENCE',
            'assessment_status': 'NOT_STARTED',
            'evidence_coverage': 0.0,
            'coverage_why_partial': [],
            'is_outdated_methodology': False,
            'current_scoring_version': SCORING_VERSION,
            'disclaimer': RISK_DISCLAIMER,
            'component_breakdown': [],
            'findings': [],
        }
    )

    if bio_comp_item.get('check_breakdown'):
        biometric_section['check_breakdown'] = bio_comp_item['check_breakdown']
        biometric_section['why_partial'] = bio_comp_item.get('why_partial', [])
    elif biometric_section.get('available'):
        biometric_section['check_breakdown'] = []
        biometric_section['why_partial'] = []

    # Overall Screening Decision — ONLY from an explicit case-level RiskAssessment decision!
    # NEVER derive overall case approval/rejection/escalation from biometric-only review.
    biometric_decision_info = {
        'decision': face_ver.officer_review_decision if face_ver is not None else 'NOT_STARTED',
        'reviewed_by_name': face_ver.reviewed_by.full_name if (face_ver is not None and face_ver.reviewed_by_id and face_ver.reviewed_by) else None,
        'reviewed_by_email': face_ver.reviewed_by.email if (face_ver is not None and face_ver.reviewed_by_id and face_ver.reviewed_by) else None,
        'notes': face_ver.officer_review_notes if face_ver is not None else '',
        'timestamp': _iso(face_ver.reviewed_at) if face_ver is not None else None,
    }

    if risk is not None and risk.officer_review_decision != 'PENDING':
        final_decision = {
            'source': 'RISK_ASSESSMENT',
            'decision': risk.officer_review_decision,
            'overall_decision': risk.officer_review_decision,
            'overall_decision_recorded': True,
            'reviewed_by_name': risk.reviewed_by.full_name if risk.reviewed_by else None,
            'reviewed_by_email': risk.reviewed_by.email if risk.reviewed_by else None,
            'notes': risk.officer_review_notes,
            'timestamp': _iso(risk.reviewed_at),
            'biometric_review': biometric_decision_info,
        }
    else:
        final_decision = {
            'source': 'NONE',
            'decision': 'PENDING HUMAN REVIEW',
            'overall_decision': 'PENDING HUMAN REVIEW',
            'overall_decision_recorded': False,
            'reviewed_by_name': None,
            'reviewed_by_email': None,
            'notes': '',
            'timestamp': None,
            'biometric_review': biometric_decision_info,
        }

    ver_num = report_version or 1
    safe_case = safe_filename_token(screening.case_number, 'SCREENING')
    pdf_filename = f'VeriShield_Screening_Report_{safe_case}_v{ver_num}.pdf'

    payload = {
        'metadata': {
            'schema_version': REPORT_SCHEMA_VERSION,
            'report_id': report_id or f'VSR-LIVE-{str(screening.id)[:8].upper()}',
            'report_version': ver_num,
            'pdf_filename': pdf_filename,
            'generated_at': _iso(generated_at),
            'source_updated_at': _iso(latest_source_ts),
            'confidentiality': 'RESTRICTED — AUTHORIZED SCREENING PERSONNEL ONLY',
            'case_number': screening.case_number,
            'screening_id': str(screening.id),
            'document_id': str(doc.id),
            'document_type': effective_doc_type,
            'overall_status': screening_assessment_status,
            'report_generation_status': report_generation_status,
            'screening_assessment_status': screening_assessment_status,
            'evidence_coverage': risk_section['evidence_coverage'],
            'risk_calculation_status': risk_calculation_status,
            'officer_decision_status': final_decision['decision'],
            'is_latest_assessment': is_latest_assessment,
            'is_stale': bool(stale_reasons),
            'stale_reasons': stale_reasons,
            'scoring_version': risk.scoring_version if risk is not None else '',
            'current_scoring_version': SCORING_VERSION,
        },
        'executive_summary': {
            'risk_index': risk_section['risk_index'],
            'risk_classification': risk_section['risk_classification'],
            'numerical_risk_category': risk_section['risk_classification'],
            'assessment_status': risk_section['assessment_status'],
            'evidence_coverage': risk_section['evidence_coverage'],
            'coverage_why_partial': risk_section.get('coverage_why_partial', []),
            'recommendation': risk_section.get('recommendation') or 'INSUFFICIENT EVIDENCE — FURTHER VERIFICATION REQUIRED',
            'final_recommendation': risk_section.get('recommendation') or 'INSUFFICIENT EVIDENCE — FURTHER VERIFICATION REQUIRED',
            'recommendation_explanation': risk_section.get('recommendation_explanation') or 'Run pending modules and calculate risk assessment.',
            'recommendation_triggers': risk_section.get('recommendation_triggers', []),
            'mandatory_review_triggers': risk_section.get('recommendation_triggers', []),
            'total_findings': sum(sev_counts.values()),
            'severity_breakdown': sev_counts,
            'narrative': risk_section.get('explanation') or (
                'Composite risk assessment has not been calculated yet. Individual module results are shown below.'
            ),
        },
        'subject_document': {
            'document_type': effective_doc_type,
            'declared_document_type': doc.document_type,
            'issuing_country': issuing_country or 'Not detected',
            'masked_document_number': mask_identifier(doc_num_raw) if doc_num_raw else 'Not detected',
            'expiry_date': expiry_date or 'Not detected',
            'classification_status': ocr_result.classification_status if ocr_result else 'NOT_STARTED',
            'ocr_status': ocr_status,
            'photo_url': f'/api/screenings/{screening.id}/photo/' if (face_ver is not None and bool(face_ver.selfie_storage_path)) else None,
            'photo_source': 'SELFIE' if (face_ver is not None and bool(face_ver.selfie_storage_path)) else 'NONE',
        },
        'watchlist_matches': [
            {
                'id': str(m.id),
                'watchlist_id': m.watchlist_entry.watchlist_id,
                'subject_name': m.watchlist_entry.subject_name,
                'document_number_masked': m.watchlist_entry.document_number_masked,
                'severity': m.watchlist_entry.severity,
                'match_type': m.match_type,
                'similarity_score': float(m.similarity_score),
                'review_status': m.review_status,
                'explanation': m.explanation,
            }
            for m in WatchlistMatch.objects.filter(screening=screening).select_related('watchlist_entry')
        ],
        'pipeline': pipeline,
        'ocr': ocr_section,
        'validation': val_summary,
        'forensics': forensics_section,
        'biometrics': biometric_section,
        'risk_assessment': risk_section,
        'officer_decision': final_decision,
        'audit_trail': audit_events,
        'limitations': STANDARD_LIMITATIONS,
    }

    # Deterministic content SHA-256 of the masked report payload (verifies snapshot fidelity, NOT document authenticity)
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    payload['metadata']['content_sha256'] = hashlib.sha256(canonical).hexdigest()
    return payload
