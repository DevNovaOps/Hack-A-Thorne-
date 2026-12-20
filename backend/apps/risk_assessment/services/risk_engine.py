"""Transactional, versioned Phase 6 composite risk calculation engine."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import models, transaction

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.screenings.models import Screening

from ..models import AssessmentStatus, RiskAssessment, RiskAssessmentFinding
from .biometric_risk import score_biometric_risk
from .configuration import (
    ALL_MODULES_COUNT,
    COMPONENT_WEIGHTS,
    RISK_DISCLAIMER,
    SCORING_VERSION,
    WEIGHTING_LIMITATION,
    classify_risk_index,
)
from .document_risk import score_ocr_risk
from .evidence_collector import collect_screening_evidence
from .forensic_risk import score_forensic_risk
from .risk_explanation import generate_recommendation_and_explanation
from .validation_risk import score_validation_risk


def calculate_risk_assessment(
    *,
    screening: Screening,
    user,
    request=None,
) -> RiskAssessment:
    """Calculate and persist a new versioned composite RiskAssessment strictly from real evidence."""
    bundle = collect_screening_evidence(screening)

    # Evaluate validation first so OCR scorer can deduplicate shared MRZ / required-field rules
    val_comp = score_validation_risk(bundle)
    seen_keys: set[str] = {f['dedup_key'] for f in val_comp['findings']}
    ocr_comp = score_ocr_risk(bundle, existing_dedup_keys=seen_keys)
    forensic_comp = score_forensic_risk(bundle)
    bio_comp = score_biometric_risk(bundle)

    components = [val_comp, ocr_comp, forensic_comp, bio_comp]

    # Collect globally deduplicated findings across all components
    deduped_findings: list[dict[str, Any]] = []
    global_keys: set[str] = set()
    for comp in components:
        for f in comp['findings']:
            key = f['dedup_key']
            if key in global_keys:
                continue
            global_keys.add(key)
            deduped_findings.append(f)

    # Normalize composite risk score strictly across eligible components with usable evidence
    eligible_comps = [c for c in components if c['eligible'] and c['score'] is not None]
    eligible_weight = sum(c['weight'] for c in eligible_comps)
    total_weight = sum(COMPONENT_WEIGHTS.values())
    coverage_pct = round((eligible_weight / total_weight) * 100.0, 2) if total_weight > 0 else 0.0

    # Store clean component breakdown JSON without embedding huge duplicate finding arrays
    breakdown_json: list[dict[str, Any]] = []
    for c in components:
        eff_weight = (
            round(c['weight'] / eligible_weight, 4)
            if c['eligible'] and eligible_weight > 0
            else 0.0
        )
        weighted_contrib = (
            round(float(c['score']) * eff_weight, 2)
            if c['eligible'] and c['score'] is not None and eligible_weight > 0
            else None
        )
        breakdown_json.append({
            'component': c['component'],
            'label': c['label'],
            'configured_weight': c['weight'],
            'effective_weight': eff_weight,
            'score': c['score'],
            'weighted_contribution': weighted_contrib,
            'eligible': c['eligible'],
            'evidence_status': c['evidence_status'],
            'coverage_state': c['coverage_state'],
            'finding_count': len(c['findings']),
            'source_record_ids': c['source_record_ids'],
            'explanation': c['explanation'],
            'limitations': c['limitations'],
        })

    if not eligible_comps or eligible_weight <= 0:
        risk_index = None
        risk_classification = 'INSUFFICIENT_EVIDENCE'
        assessment_status = AssessmentStatus.INSUFFICIENT_EVIDENCE
    else:
        raw_weighted = sum(float(c['score']) * c['weight'] for c in eligible_comps) / eligible_weight
        risk_index = round(max(0.0, min(100.0, raw_weighted)), 2)
        risk_classification = classify_risk_index(risk_index)
        assessment_status = (
            AssessmentStatus.COMPLETE
            if len(eligible_comps) == ALL_MODULES_COUNT
            else AssessmentStatus.PARTIAL_ASSESSMENT
        )

    rec, rec_expl, expl = generate_recommendation_and_explanation(
        risk_index=risk_index,
        risk_classification=risk_classification,
        assessment_status=assessment_status,
        evidence_coverage=coverage_pct,
        components=components,
        findings=deduped_findings,
    )

    evidence_summary = {
        'total_modules': ALL_MODULES_COUNT,
        'eligible_modules': len(eligible_comps),
        'coverage_percent': coverage_pct,
        'modules': {
            c['component']: {
                'label': c['label'],
                'evidence_status': c['evidence_status'],
                'coverage_state': c['coverage_state'],
                'eligible': c['eligible'],
            }
            for c in components
        },
        'weighting_limitation': WEIGHTING_LIMITATION,
    }

    with transaction.atomic():
        locked = Screening.objects.select_for_update().get(pk=screening.pk)
        last_ver = (
            RiskAssessment.objects.filter(screening=locked).aggregate(m=models.Max('version'))['m'] or 0
        )
        assessment = RiskAssessment.objects.create(
            screening=locked,
            document=locked.document,
            user=user,
            version=last_ver + 1,
            risk_index=Decimal(f'{risk_index:.2f}') if risk_index is not None else None,
            risk_classification=risk_classification,
            assessment_status=assessment_status,
            evidence_coverage=Decimal(f'{coverage_pct:.2f}'),
            scoring_version=SCORING_VERSION,
            component_breakdown=breakdown_json,
            evidence_summary=evidence_summary,
            source_references=bundle.source_references(),
            explanation=expl,
            recommendation=rec,
            recommendation_explanation=rec_expl,
            disclaimer=RISK_DISCLAIMER,
        )

        if deduped_findings:
            RiskAssessmentFinding.objects.bulk_create([
                RiskAssessmentFinding(
                    assessment=assessment,
                    dedup_key=f['dedup_key'],
                    source_module=f['source_module'],
                    source_record_id=f.get('source_record_id', ''),
                    source_route=f.get('source_route', ''),
                    title=f['title'],
                    severity=f['severity'],
                    risk_contribution=Decimal(f"{float(f['risk_contribution']):.2f}"),
                    explanation=f['explanation'],
                    evidence_reference=f.get('evidence_reference', ''),
                    review_recommendation=f.get('review_recommendation', ''),
                    metadata=f.get('metadata', {}),
                )
                for f in deduped_findings
            ])

        # Mirror computed screening.risk_score (nullable when insufficient evidence) without touching module records
        locked.risk_score = assessment.risk_index
        locked.save(update_fields=['risk_score', 'updated_at'])

    record_audit_event(
        AuditEventType.RISK_ASSESSMENT_CALCULATED,
        user=user,
        entity_type='risk_assessment',
        entity_id=str(assessment.id),
        request=request,
        metadata={
            'screening_id': str(screening.id),
            'version': assessment.version,
            'risk_index': float(assessment.risk_index) if assessment.risk_index is not None else None,
            'risk_classification': assessment.risk_classification,
            'assessment_status': assessment.assessment_status,
            'evidence_coverage': float(assessment.evidence_coverage),
            'scoring_version': assessment.scoring_version,
            'finding_count': len(deduped_findings),
        },
    )
    return assessment
