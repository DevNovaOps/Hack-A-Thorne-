"""Transactional, versioned Phase 6/7 composite risk calculation engine.

Honest evidence coverage factors:
  - Fully evaluated eligible module:    1.00 * configured_weight
  - Partially evaluated eligible module: 0.70 * configured_weight (e.g. unverified static liveness
                                         or only traditional forensics without AI model)
  - Not run / unavailable / failed:      0.00 * configured_weight (excluded from denominator)

Composite risk formula (deterministic, reproducible, bounded [0, 100]):
  risk_index = sum(score_i * configured_weight_i for i in eligible) / sum(configured_weight_i for i in eligible)
"""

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

PARTIAL_COVERAGE_FACTOR = 0.70


def _severity_breakdown(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts = {'CRITICAL': 0, 'HIGH': 0, 'MEDIUM': 0, 'LOW': 0, 'INFO': 0}
    for f in findings:
        sev = str(f.get('severity') or 'INFO').upper()
        if sev in counts:
            counts[sev] += 1
    return counts


def _completeness_label(comp: dict[str, Any]) -> str:
    if not comp['eligible']:
        if comp.get('evidence_status') == 'PROCESSING_FAILED':
            return 'FAILED'
        return 'NOT_EVALUATED'
    if comp.get('coverage_state') == 'partial':
        return 'PARTIALLY_EVALUATED'
    return 'FULLY_EVALUATED'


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

    # Score denominator uses configured weight of eligible modules;
    # evidence_coverage honestly credits partial evaluation at 0.70 instead of claiming 100%!
    eligible_comps = [c for c in components if c['eligible'] and c['score'] is not None]
    eligible_weight = sum(c['weight'] for c in eligible_comps)
    total_weight = sum(COMPONENT_WEIGHTS.values())

    weighted_coverage_units = 0.0
    for c in eligible_comps:
        factor = PARTIAL_COVERAGE_FACTOR if c.get('coverage_state') == 'partial' else 1.0
        weighted_coverage_units += c['weight'] * factor
    coverage_pct = round((weighted_coverage_units / total_weight) * 100.0, 2) if total_weight > 0 else 0.0
    fully_evaluated_count = sum(1 for c in eligible_comps if c.get('coverage_state') == 'completed')

    # Build rich, explainable per-component breakdown JSON (zero duplicate finding blobs)
    breakdown_json: list[dict[str, Any]] = []
    coverage_why_partial: list[str] = []
    for c in components:
        eff_weight = (
            round(c['weight'] / eligible_weight, 4)
            if c['eligible'] and eligible_weight > 0
            else 0.0
        )
        raw_weighted_contrib = (
            round(float(c['score']) * float(c['weight']), 2)
            if c['eligible'] and c['score'] is not None
            else None
        )
        weighted_contrib = (
            round(float(c['score']) * eff_weight, 2)
            if c['eligible'] and c['score'] is not None and eligible_weight > 0
            else None
        )
        factor = (
            PARTIAL_COVERAGE_FACTOR
            if c['eligible'] and c.get('coverage_state') == 'partial'
            else (1.0 if c['eligible'] else 0.0)
        )
        comp_why_partial = list(c.get('why_partial') or [])
        if not c['eligible']:
            coverage_why_partial.append(f"{c['label']} (0/{int(round(c['weight'] * 100))}%): {c['evidence_status']}.")
        elif c.get('coverage_state') == 'partial':
            pct_earned = round(c['weight'] * factor * 100, 1)
            pct_max = int(round(c['weight'] * 100))
            reason_txt = ' '.join(comp_why_partial) if comp_why_partial else 'Partial checks completed.'
            coverage_why_partial.append(f"{c['label']} ({pct_earned:.1f}/{pct_max}%): {reason_txt}")

        penalty_reasons = [
            f"{f['title']} (+{float(f['risk_contribution']):.1f} pts)"
            for f in c['findings']
            if float(f.get('risk_contribution') or 0) > 0
        ]
        zero_reasons: list[str] = []
        if not c['eligible']:
            zero_reasons.append(f"Excluded from calculation ({c['evidence_status']}).")
        elif float(c['score'] or 0) == 0.0:
            zero_reasons.append('No risk-contributing anomalies or failures triggered in evaluated evidence.')
        breakdown_json.append({
            'component': c['component'],
            'label': c['label'],
            'configured_weight': c['weight'],
            'effective_weight': eff_weight,
            'coverage_factor': factor,
            'coverage_earned_pct': round(c['weight'] * factor * 100, 2),
            'score': c['score'],
            'raw_weighted_contribution': raw_weighted_contrib,
            'weighted_contribution': weighted_contrib,
            'eligible': c['eligible'],
            'evidence_status': c['evidence_status'],
            'evidence_completeness': _completeness_label(c),
            'coverage_state': c['coverage_state'],
            'finding_count': len(c['findings']),
            'severity_breakdown': _severity_breakdown(c['findings']),
            'reasons_for_penalties': penalty_reasons,
            'reasons_for_zero_contribution': zero_reasons,
            'why_partial': comp_why_partial,
            'check_breakdown': c.get('check_breakdown', []),
            'checks_completed': c.get('checks_completed'),
            'checks_total': c.get('checks_total'),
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
            if fully_evaluated_count == ALL_MODULES_COUNT
            else AssessmentStatus.PARTIAL_ASSESSMENT
        )

    rec, rec_expl, expl, rec_triggers = generate_recommendation_and_explanation(
        risk_index=risk_index,
        risk_classification=risk_classification,
        assessment_status=assessment_status,
        evidence_coverage=coverage_pct,
        components=components,
        findings=deduped_findings,
    )

    overall_sev = _severity_breakdown(deduped_findings)
    evidence_summary = {
        'total_modules': ALL_MODULES_COUNT,
        'eligible_modules': len(eligible_comps),
        'fully_evaluated_modules': fully_evaluated_count,
        'coverage_percent': coverage_pct,
        'coverage_numerator': round(weighted_coverage_units, 4),
        'coverage_denominator': round(total_weight, 4),
        'eligible_weight_sum': round(eligible_weight, 4),
        'is_renormalized': bool(eligible_comps and abs(eligible_weight - total_weight) > 1e-6),
        'coverage_why_partial': coverage_why_partial,
        'coverage_definition': (
            f'Weighted coverage = {weighted_coverage_units:.3f} / {total_weight:.2f} = {coverage_pct:.1f}%. '
            'Fully evaluated modules earn 100% of their configured weight; partially evaluated '
            'modules (e.g. unverified static liveness or missing AI forensic pass) earn 70%; '
            'unrun, unavailable, or failed modules earn 0%.'
        ),
        'formula': (
            'raw_contribution_i = score_i * configured_weight_i; '
            'risk_index = sum(score_i * configured_weight_i) / sum(configured_weight_i) over eligible modules'
        ),
        'severity_breakdown': overall_sev,
        'recommendation_triggers': rec_triggers,
        'modules': {
            c['component']: {
                'label': c['label'],
                'evidence_status': c['evidence_status'],
                'evidence_completeness': _completeness_label(c),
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
